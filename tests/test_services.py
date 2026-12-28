"""Opt-in real services. Uses isolated random schemas/databases, then cleans them up."""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
import pytest
from shramii.storage import Store, tomorrow
from shramii.graph import Agent
from shramii.models import CallInput

@pytest.fixture
def pg(tmp_path):
    dsn=os.getenv('TEST_POSTGRES_DSN')
    if not dsn:
        pytest.skip('TEST_POSTGRES_DSN not configured')
    import psycopg
    from psycopg.conninfo import make_conninfo
    schema='test_'+uuid.uuid4().hex
    admin=psycopg.connect(dsn,autocommit=True)
    admin.execute(f'CREATE SCHEMA {schema}')
    isolated=make_conninfo(dsn,options=f'-c search_path={schema}')
    store=Store(tmp_path,dsn=isolated); store.seed()
    yield store, isolated
    store.close()
    admin.execute(f'DROP SCHEMA {schema} CASCADE'); admin.close()


def test_postgres_schedule_and_unique_slot(pg):
    store,_=pg
    import psycopg
    store.execute("INSERT INTO visits VALUES ('extra','c14',?,'booked','test')", (tomorrow(),))
    with pytest.raises(psycopg.errors.UniqueViolation):
        store.execute("INSERT INTO schedule VALUES ('extra','t1',?,'09:00-11:00',0)", (tomorrow(),))
    result=store.decide('v01','cancelled','test')
    assert result['backfilled_visit']=='wait-w1'
    assert len(store.schedule())==10
    query=__import__('pathlib').Path('sql/tomorrow_schedule.sql').read_text()
    assert len(store.rows(query))==1


def test_postgres_concurrent_last_slot(pg, tmp_path):
    store,dsn=pg
    store.decide('v01','confirmed','test','16:00-18:00')
    def allocate(vid):
        s=Store(tmp_path/vid,dsn=dsn)
        try:
            return s.decide(vid,'confirmed','test','16:00-18:00')['status']
        finally:
            s.close()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(allocate,['v02','v03']))
    assert sorted(results)==['confirmed','human_review']


def test_real_mongo_persistence_and_handoff_query(pg,monkeypatch,tmp_path):
    uri=os.getenv('TEST_MONGO_URI')
    if not uri:
        pytest.skip('TEST_MONGO_URI not configured')
    from pymongo import MongoClient
    store,dsn=pg
    dbname='test_'+uuid.uuid4().hex
    monkeypatch.setenv('POSTGRES_DSN',dsn)
    monkeypatch.setenv('MONGO_URI',uri)
    monkeypatch.setenv('MONGO_DATABASE',dbname)
    services=Store(tmp_path/'services',services=True)
    agent=Agent(services)
    try:
        agent.run(CallInput(visit_id='v01',key='1',reply='Burning smell',request_id='mongo-human'))
        document=services.mongo.find_one({'decision.human_handoff':True})
        assert document and document['extracted_json']['urgent']
        assert document['transcript'] and document['decision']['reason']
        assert services.flush_outbox()==[]
    finally:
        agent.close()
        services.mongo_client.drop_database(dbname)
        services.close()


def test_postgres_committed_operation_replay(pg):
    store, _ = pg
    a = store.decide('v01','confirmed','replay','16:00-18:00',operation_id='pg-replayed-operation')
    b = store.decide('v01','confirmed','replay','16:00-18:00',operation_id='pg-replayed-operation')
    assert a == b and b['backfilled_visit'] == 'wait-w1'
    assert len(store.rows('SELECT * FROM decision_results')) == 1
