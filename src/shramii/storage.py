"""Relational source of truth, atomic scheduling and retryable document outbox."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from .models import SLOTS

ROOT = Path(__file__).resolve().parents[2]

def tomorrow():
    return (datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)).isoformat()

class Store:
    def __init__(self, runtime: Path, services=False, dsn=None, mongo_uri=None, mongo_database=None):
        self.runtime = Path(runtime)
        self.runtime.mkdir(parents=True, exist_ok=True)
        self.pg = services or dsn is not None
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row
            self.db = psycopg.connect(dsn or os.environ["POSTGRES_DSN"], autocommit=True, row_factory=dict_row, connect_timeout=5)
        else:
            self.db = sqlite3.connect(self.runtime / "bookings.sqlite", isolation_level=None, timeout=20)
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("PRAGMA journal_mode=WAL")
        for stmt in (ROOT / "sql/schema.sql").read_text().split(";"):
            if stmt.strip():
                self.db.execute(stmt)
        self.mongo = None
        if services:
            from pymongo import MongoClient
            self.mongo_client = MongoClient(mongo_uri or os.environ["MONGO_URI"], serverSelectionTimeoutMS=3000)
            self.mongo = self.mongo_client[mongo_database or os.getenv("MONGO_DATABASE", "shramii")].agent_runs

    def execute(self, sql, args=()):
        return self.db.execute(sql.replace("?", "%s") if self.pg else sql, args)

    def rows(self, sql, args=()):
        return [dict(r) for r in self.execute(sql, args).fetchall()]

    @contextmanager
    def transaction(self):
        self.execute("BEGIN" if self.pg else "BEGIN IMMEDIATE")
        try:
            if self.pg:
                # Coarse lock is intentional for a 10-visit demo; safe across workers.
                self.execute("LOCK TABLE schedule, waiting_list, visits, customers IN EXCLUSIVE MODE")
            yield
            self.execute("COMMIT")
        except BaseException:
            self.execute("ROLLBACK")
            raise

    def seed(self, date=None):
        date = date or tomorrow()
        with self.transaction():
            if self.rows("SELECT id FROM visits LIMIT 1"):
                return
            for i in range(1, 15):
                self.execute("INSERT INTO customers VALUES (?,?,?,0)", (f"c{i:02}", f"Mock Customer {i:02}", "hi" if i % 2 else "en"))
            for i in range(1, 4):
                self.execute("INSERT INTO technicians VALUES (?,?)", (f"t{i}", f"Technician {i}"))
            # First three windows full; last window has one booking and two openings.
            for i in range(1, 11):
                self.execute("INSERT INTO visits VALUES (?,?,?,'booked','Awaiting confirmation')", (f"v{i:02}", f"c{i:02}", date))
                self.execute("INSERT INTO schedule VALUES (?,?,?,?,0)", (f"v{i:02}", f"t{(i-1)%3+1}", date, SLOTS[(i-1)//3]))
            for i in range(11, 15):
                self.execute("INSERT INTO waiting_list VALUES (?,?,?,1,NULL,'waiting')", (f"w{i-10}", f"c{i:02}", i-10))

    def visit(self, visit_id):
        rows = self.rows("SELECT v.*, c.do_not_call FROM visits v JOIN customers c ON c.id=v.customer_id WHERE v.id=?", (visit_id,))
        if not rows:
            raise ValueError(f"Unknown visit: {visit_id}")
        return rows[0]

    def save_call(self, call, outcome):
        previous = self.rows("SELECT * FROM call_responses WHERE request_id=?", (call.request_id,))
        if previous:
            p = previous[0]
            if (p["visit_id"], p["key_pressed"], p["raw_reply"]) != (call.visit_id, call.key, call.reply):
                raise ValueError("request_id already belongs to different input")
            return
        self.execute("INSERT INTO call_responses VALUES (?,?,?,?,?,?)", (call.request_id, call.visit_id, call.key, call.reply, outcome, datetime.now(ZoneInfo("UTC")).isoformat()))

    def _backfill(self, freed):
        if not freed:
            return None
        candidates = self.rows("""SELECT w.* FROM waiting_list w JOIN customers c ON c.id=w.customer_id
          WHERE w.status='waiting' AND w.ready=1 AND c.do_not_call=0
          AND (w.preferred_slot IS NULL OR w.preferred_slot=?) ORDER BY w.priority, w.id""", (freed["slot"],))
        if not candidates:
            return None
        w = candidates[0]
        vid = "wait-" + w["id"]
        self.execute("INSERT INTO visits VALUES (?,?,?,'confirmed',?)", (vid, w["customer_id"], freed["service_date"], "Preconfirmed waiting customer fills a released compatible slot"))
        self.execute("INSERT INTO schedule VALUES (?,?,?,?,1)", (vid, freed["technician_id"], freed["service_date"], freed["slot"]))
        self.execute("UPDATE waiting_list SET status='assigned' WHERE id=?", (w["id"],))
        return vid

    def decide(self, visit_id, action, reason, preferred_slot=None, operation_id=None):
        if action not in {'confirmed', 'cancelled', 'opted_out', 'human_review', 'retry_pending'}:
            raise ValueError('Unsupported scheduling action')
        if preferred_slot is not None and preferred_slot not in SLOTS:
            raise ValueError('Unsupported preferred slot')
        fingerprint = json.dumps([visit_id, action, reason, preferred_slot], ensure_ascii=False)
        with self.transaction():
            if operation_id:
                previous = self.rows('SELECT * FROM decision_results WHERE operation_id=?', (operation_id,))
                if previous:
                    if previous[0]['input_json'] != fingerprint:
                        raise ValueError('operation_id already belongs to a different decision')
                    return json.loads(previous[0]['result_json'])
            visit = self.visit(visit_id)
            allocated = self.rows("SELECT * FROM schedule WHERE visit_id=?", (visit_id,))
            old = allocated[0] if allocated else None
            backfill = None
            if action in {"cancelled", "opted_out"}:
                if action == "opted_out":
                    self.execute("UPDATE customers SET do_not_call=1 WHERE id=?", (visit["customer_id"],))
                self.execute("DELETE FROM schedule WHERE visit_id=?", (visit_id,))
                backfill = self._backfill(old)
            elif action == "confirmed":
                if visit["do_not_call"]:
                    action, reason = "human_review", "Opted-out customer requires human consent review"
                elif not preferred_slot:
                    action, reason = "human_review", "No precise preferred slot provided"
                elif old and old["slot"] == preferred_slot:
                    self.execute("UPDATE schedule SET dispatch_ready=1 WHERE visit_id=?", (visit_id,))
                else:
                    free = self.rows("""SELECT t.id FROM technicians t WHERE NOT EXISTS
                        (SELECT 1 FROM schedule s WHERE s.technician_id=t.id AND s.service_date=? AND s.slot=?) ORDER BY t.id""", (visit["service_date"], preferred_slot))
                    if not free:
                        action, reason = "human_review", "Requested slot is full; retain original hold and ask a human for alternatives"
                    else:
                        self.execute("DELETE FROM schedule WHERE visit_id=?", (visit_id,))
                        self.execute("INSERT INTO schedule VALUES (?,?,?,?,1)", (visit_id, free[0]["id"], visit["service_date"], preferred_slot))
                        backfill = self._backfill(old)
            if action in {"human_review", "retry_pending"}:
                self.execute("UPDATE schedule SET dispatch_ready=0 WHERE visit_id=?", (visit_id,))
            self.execute("UPDATE visits SET status=?, reason=? WHERE id=?", (action, reason, visit_id))
            result = {"status": action, "reason": reason, "backfilled_visit": backfill,
                      "human_handoff": action == "human_review"}
            if operation_id:
                self.execute('INSERT INTO decision_results VALUES (?,?,?,?)',
                             (operation_id, visit_id, fingerprint, json.dumps(result, ensure_ascii=False)))
            return result

    def schedule(self, date=None):
        return self.rows("""SELECT s.*, t.name AS technician, c.name AS customer, v.status, v.reason
           FROM schedule s JOIN visits v ON v.id=s.visit_id JOIN customers c ON c.id=v.customer_id
           JOIN technicians t ON t.id=s.technician_id WHERE s.service_date=? ORDER BY t.id,s.slot""", (date or tomorrow(),))

    def persist_document(self, doc):
        payload = json.dumps(doc, ensure_ascii=False)
        self.execute("INSERT INTO outbox (id,payload,delivered) VALUES (?,?,0) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload, delivered=0", (doc["request_id"], payload))
        self.flush_outbox()

    def flush_outbox(self):
        for row in self.rows("SELECT * FROM outbox WHERE delivered=0"):
            doc = json.loads(row["payload"])
            try:
                if self.mongo is not None:
                    self.mongo.replace_one({"_id": row["id"]}, {"_id": row["id"], **doc}, upsert=True)
                else:
                    dest = self.runtime / "documents"
                    dest.mkdir(exist_ok=True)
                    p = dest / (row["id"] + ".json")
                    tmp = p.with_suffix(".tmp")
                    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2))
                    tmp.replace(p)
            except Exception:
                # SQL remains authoritative; pending payload is retained for explicit retry.
                continue
            self.execute("UPDATE outbox SET delivered=1 WHERE id=? AND payload=?", (row["id"], row["payload"]))
        return self.rows("SELECT id FROM outbox WHERE delivered=0")

    def close(self):
        self.db.close()
        if self.mongo is not None:
            self.mongo_client.close()
