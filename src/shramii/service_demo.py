"""Repeatable service evidence in a fresh named PostgreSQL schema and Mongo database."""
import json
import os
from datetime import datetime, timezone
from uuid import uuid4
from pathlib import Path
from dotenv import load_dotenv
from .storage import Store, ROOT, tomorrow
from .graph import Agent
from .models import CallInput


def run_service_demo(model='offline'):
    import psycopg
    from psycopg.conninfo import make_conninfo
    from psycopg import sql
    load_dotenv(ROOT / '.env')
    dsn = os.getenv('POSTGRES_DSN')
    uri = os.getenv('MONGO_URI')
    if not dsn or not uri:
        raise ValueError('Set POSTGRES_DSN and MONGO_URI for the local Compose services')
    name = 'demo_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_') + uuid4().hex[:6]
    # A new schema avoids old service-date data and preserves earlier demonstrations.
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(name)))
    isolated = make_conninfo(dsn, options=f'-c search_path={name}')
    store = Store(ROOT / 'runtime' / name, services=True, dsn=isolated, mongo_uri=uri, mongo_database=name)
    store.seed()
    agent = Agent(store, model)
    try:
        runs = []
        for row in json.loads((ROOT / 'data/cases.json').read_text()):
            result = agent.run(CallInput(**{k:row[k] for k in ['visit_id','key','reply']}, request_id=f'{name}-case-{row["case"]}'))
            runs.append({'case':row['case'], 'expected':row['expected'], 'actual':result['decision']['status'],
                         'passed':result['decision']['status'] == row['expected'] and not result.get('error'),
                         'result':{k:v for k,v in result.items() if not k.startswith('__')}})
        for vid, slot in [('v05','11:00-13:00'), ('v09','14:00-16:00')]:
            result = agent.run(CallInput(visit_id=vid, key='1', reply=f'Fridge not cooling; near Metro; {slot}', request_id=f'{name}-{vid}'))
            runs.append({'visit_id':vid, 'passed':result['decision']['status'] == 'confirmed' and not result.get('error'),
                         'result':{k:v for k,v in result.items() if not k.startswith('__')}})
        pending = store.flush_outbox()
        documents = list(store.mongo.find({'decision.human_handoff':True}, {'_id':0}))
        query = (ROOT / 'sql/tomorrow_schedule.sql').read_text()
        dispatch = store.rows(query)
        collisions = store.rows('SELECT technician_id,service_date,slot,COUNT(*) AS count FROM schedule GROUP BY technician_id,service_date,slot HAVING COUNT(*)>1')
        counts = {table:store.rows(f'SELECT COUNT(*) AS count FROM {table}')[0]['count']
                  for table in ['customers','technicians','visits','waiting_list','schedule','call_responses','outbox','decision_results']}
        report = {
            'checked_at':datetime.now(timezone.utc).isoformat(), 'model_mode':model,
            'postgres_version':store.rows('SELECT version() AS version')[0]['version'],
            'mongo_version':store.mongo_client.server_info()['version'], 'postgres_schema':name, 'mongo_database':name,
            'date':tomorrow(), 'sql_query':query, 'dispatch_query_result':dispatch,
            'mongo_query':{'decision.human_handoff':True}, 'mongo_handoff_documents':documents,
            'pending_outbox':pending, 'duplicate_slots':collisions, 'counts':counts, 'runs':runs, 'schedule':store.schedule(),
        }
        report['passed'] = all(r['passed'] for r in runs) and not pending and not collisions and len(dispatch)==4 and len(documents)==4
        destination = ROOT / 'artifacts' / ('services-live-readback.json' if model != 'offline' else 'services-readback.json')
        destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        (ROOT / 'artifacts/demo-schedule.sql').write_text(f'SET search_path TO {name};\n' + query)
        (ROOT / 'artifacts/demo-human-cases.js').write_text(f'const demo = db.getSiblingDB("{name}");\nprintjson(demo.agent_runs.find({{"decision.human_handoff":true}}).toArray());\n')
        print(json.dumps({k:report[k] for k in ['passed','model_mode','date','postgres_schema','mongo_database','counts']}, indent=2))
        print(f'Dispatch-ready visits: {len(dispatch)}; human documents: {len(documents)}; duplicate slots: {len(collisions)}; pending outbox: {len(pending)}')
        if not report['passed']:
            raise ValueError(f'Service demo failed. Inspect {destination.name} for scenario results.')
        return report
    finally:
        agent.close()
        store.close()
