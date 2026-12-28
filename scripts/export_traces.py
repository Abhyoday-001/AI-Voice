"""Export verified mock traces with account identifiers and private URLs removed."""
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
from langsmith import Client
from shramii.storage import ROOT

UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', re.I)
PRIVATE_URL = re.compile(r'https://(?:aws\.|eu\.|apac\.)?smith\.langchain\.com/[^\s"<>]+')
DROP = {'id','run_id','trace_id','project_id','workspace_id','parent_run_id','headers','authorization','api_key','config','metadata','dotted_order'}


def sanitize(value):
    if hasattr(value, 'model_dump'):
        value = value.model_dump()
    if isinstance(value, dict):
        return {k:('sample-request' if k == 'request_id' else sanitize(v)) for k,v in value.items()
                if k not in DROP and not k.startswith('__') and 'api_key' not in k.lower()}
    if isinstance(value, (list,tuple)):
        return [sanitize(v) for v in value]
    if isinstance(value, str):
        value = UUID.sub('redacted-id', PRIVATE_URL.sub('[private-url-removed]', value))
        for key in ['GEMINI_API_KEY','GOOGLE_API_KEY','OPENAI_API_KEY','LANGSMITH_API_KEY']:
            secret = os.getenv(key)
            if secret:
                value = value.replace(secret, '[credential-removed]')
        return value
    if value is None or isinstance(value, (bool,int,float)):
        return value
    return sanitize(str(value))


def main():
    load_dotenv(ROOT/'.env')
    records = json.loads((ROOT/'artifacts/langsmith-traces.json').read_text())
    client = Client(timeout_ms=20000)
    destination = ROOT/'artifacts/traces'
    destination.mkdir(exist_ok=True)
    for record in records:
        runs = list(client.list_runs(project_name=os.getenv('LANGSMITH_PROJECT','shramii-voice-agent'), trace_id=record['run_id'], limit=100))
        if not runs:
            raise ValueError('No remote spans returned for a verified trace')
        runs.sort(key=lambda run: run.start_time)
        ids = {str(run.id):f'span-{n+1:02}' for n,run in enumerate(runs)}
        spans = []
        for run in runs:
            span = {
                'span':ids[str(run.id)], 'parent':ids.get(str(run.parent_run_id)),
                'name':run.name, 'type':run.run_type,
                'started_at':run.start_time.isoformat(),
                'ended_at':run.end_time.isoformat() if run.end_time else None,
                'status':'failed' if run.error else 'completed',
                'error':sanitize(run.error.splitlines()[0]) if run.error else None,
                'inputs':sanitize(run.inputs), 'outputs':sanitize(run.outputs),
            }
            for field in ['total_tokens','prompt_tokens','completion_tokens']:
                value = getattr(run,field,None)
                if value is not None:
                    span[field] = value
            spans.append(span)
        root = next(run for run in runs if str(run.id) == record['run_id'])
        expected_failure = record['kind'] == 'failed'
        if bool(root.error) != expected_failure:
            raise ValueError('Unexpected remote trace status')
        document = {'source':'LangSmith API readback','exported_at':datetime.now(timezone.utc).isoformat(),
                    'kind':record['kind'],'model_mode':record['model_mode'],
                    'root_status':'failed' if root.error else 'completed',
                    'redactions':['account and run identifiers','private URLs','credential fields','internal configuration'],
                    'spans':spans}
        payload = json.dumps(document,ensure_ascii=False,indent=2)+'\n'
        for name in ['GEMINI_API_KEY','GOOGLE_API_KEY','OPENAI_API_KEY','LANGSMITH_API_KEY']:
            secret = os.getenv(name)
            if secret and secret in payload:
                raise ValueError('Credential found in trace export')
        (destination/f'{record["kind"]}.json').write_text(payload)
        print(f'Exported {record["kind"]} trace: {len(spans)} spans, account identifiers removed.')

if __name__ == '__main__':
    main()
