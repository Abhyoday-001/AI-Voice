"""Run the project verification suite and save its results."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone
from xml.etree import ElementTree
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--services', action='store_true', help='Require real PostgreSQL and MongoDB tests')
    parser.add_argument('--live', action='store_true', help='Exercise the configured hosted model and private LangSmith traces')
    args = parser.parse_args()
    load_dotenv(ROOT / '.env')
    env = dict(os.environ)
    env['LANGSMITH_TRACING'] = 'false'
    if args.services:
        env['TEST_POSTGRES_DSN'] = env.get('POSTGRES_DSN', 'postgresql://shramii:local_demo_only@localhost:55432/shramii')
        env['TEST_MONGO_URI'] = env.get('MONGO_URI', 'mongodb://localhost:57017')
    else:
        env.pop('TEST_POSTGRES_DSN', None)
        env.pop('TEST_MONGO_URI', None)
    steps = [
        ('dependency-integrity', ['-m','pip','check'], False),
        ('automated-tests', ['-m','pytest','-q','--junitxml=artifacts/pytest-final.xml'], False),
        ('eight-cases-and-batch', ['-m','shramii','demo'], False),
    ]
    if args.services:
        steps.append(('real-database-demo', ['scripts/service_demo.py'], False))
    if args.live:
        steps.extend([
            ('bilingual-model-and-tracing', ['-m','shramii','check-apis','--live'], True),
            ('successful-and-failed-remote-traces', ['-m','shramii','trace-demo'], True),
        ])
        if args.services:
            steps.append(('hosted-model-with-real-databases', ['scripts/service_demo.py','--model',env.get('SHRAMII_MODEL','gemini')], True))
    results = []
    for name, command, trace in steps:
        child_env = {**env, 'LANGSMITH_TRACING':'true' if trace else 'false'}
        print(f'\nRunning {name}', flush=True)
        process = subprocess.run([sys.executable,*command], cwd=ROOT, env=child_env, text=True, capture_output=True)
        log = process.stdout + process.stderr
        # Exact secrets are scrubbed even if a provider includes a credential in an error.
        for key in ['GEMINI_API_KEY','GOOGLE_API_KEY','OPENAI_API_KEY','LANGSMITH_API_KEY']:
            value = env.get(key)
            if value:
                log = log.replace(value, '[REDACTED]')
        (ROOT/'artifacts'/f'final-{name}.txt').write_text(log)
        print(log[-6000:], end='' if log.endswith('\n') else '\n')
        results.append({'name':name,'passed':process.returncode==0,'exit_code':process.returncode})
    report = {'checked_at':datetime.now(timezone.utc).isoformat(), 'services_requested':args.services,
              'live_requested':args.live, 'model':env.get('GEMINI_MODEL') if env.get('SHRAMII_MODEL')=='gemini' else env.get('OPENAI_MODEL'),
              'checks':results}
    suites = ElementTree.parse(ROOT/'artifacts/pytest-final.xml').getroot().findall('testsuite')
    report['tests'] = {key:sum(int(s.attrib.get(key,0)) for s in suites) for key in ['tests','failures','errors','skipped']}
    report['passed'] = all(r['passed'] for r in results) and (not args.services or report['tests']['skipped']==0)
    report['demo_status'] = 'verified' if report['passed'] else 'verification incomplete'
    (ROOT/'artifacts/final-check.json').write_text(json.dumps(report,indent=2)+'\n')
    subprocess.run([sys.executable,'scripts/build_demo.py'], cwd=ROOT, env=env, check=True)
    print('\nFinal observed results')
    print(json.dumps(report,indent=2))
    return 0 if report['passed'] else 1

if __name__ == '__main__':
    raise SystemExit(main())
