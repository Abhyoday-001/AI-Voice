-- PostgreSQL schema. SQLite demo uses the same portable DDL with foreign_keys=ON.
CREATE TABLE IF NOT EXISTS customers (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, language TEXT NOT NULL,
 do_not_call INTEGER NOT NULL DEFAULT 0 CHECK (do_not_call IN (0,1))
);
CREATE TABLE IF NOT EXISTS technicians (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS visits (
 id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
 service_date TEXT NOT NULL, status TEXT NOT NULL,
 reason TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS waiting_list (
 id TEXT PRIMARY KEY, customer_id TEXT NOT NULL UNIQUE REFERENCES customers(id),
 priority INTEGER NOT NULL, ready INTEGER NOT NULL CHECK (ready IN (0,1)),
 preferred_slot TEXT, status TEXT NOT NULL DEFAULT 'waiting'
);
CREATE TABLE IF NOT EXISTS schedule (
 visit_id TEXT PRIMARY KEY REFERENCES visits(id),
 technician_id TEXT NOT NULL REFERENCES technicians(id), service_date TEXT NOT NULL,
 slot TEXT NOT NULL CHECK (slot IN ('09:00-11:00','11:00-13:00','14:00-16:00','16:00-18:00')),
 dispatch_ready INTEGER NOT NULL DEFAULT 0 CHECK (dispatch_ready IN (0,1)),
 UNIQUE (technician_id, service_date, slot)
);
CREATE TABLE IF NOT EXISTS call_responses (
 request_id TEXT PRIMARY KEY, visit_id TEXT NOT NULL REFERENCES visits(id),
 key_pressed TEXT, raw_reply TEXT NOT NULL, outcome TEXT NOT NULL,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outbox (
 id TEXT PRIMARY KEY, payload TEXT NOT NULL, delivered INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS decision_results (
 operation_id TEXT PRIMARY KEY, visit_id TEXT NOT NULL REFERENCES visits(id),
 input_json TEXT NOT NULL, result_json TEXT NOT NULL
);
