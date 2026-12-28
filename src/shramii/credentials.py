"""Local credential setup and explicit, bounded API checks."""
import getpass
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from dotenv import dotenv_values, load_dotenv
from .storage import ROOT

REMEDIES = {
    'AuthenticationError': 'Create or copy a valid OpenAI key and run setup-keys again.',
    'PermissionDeniedError': 'Check the OpenAI project permissions for this key and model.',
    'RateLimitError': 'Check API billing credits and rate limits in your OpenAI account.',
    'NotFoundError': 'Choose a model available to your OpenAI project in OPENAI_MODEL.',
    'APITimeoutError': 'The model request timed out. Check connectivity and retry.',
    'APIConnectionError': 'Check network connectivity and proxy settings, then retry.',
    'ChatGoogleGenerativeAIError': 'Check the Gemini key, model access and free-tier quota in Google AI Studio.',
    'GoogleModelNotFoundError': 'This model is unavailable for your account. Select a supported free-tier GEMINI_MODEL.',
    'GoogleResourceExhaustedError': 'The free-tier quota was reached. Wait for quota reset before retrying.',
    'ClientError': 'Check the Gemini key and free-tier model availability. A 429 requires waiting for quota to reset.',
    'LangSmithAuthError': 'Check the LangSmith key, endpoint and workspace ID.',
    'LangSmithConnectionError': 'Check connectivity and the LangSmith regional endpoint.',
}


def write_env(path, updates):
    """Preserve unrelated entries and write atomically with owner-only permissions."""
    path = Path(path)
    if path.is_symlink():
        raise ValueError('The .env path must be a regular file')
    existing = path.read_text() if path.exists() else (ROOT / '.env.example').read_text()
    lines = existing.splitlines()
    remaining = dict(updates)
    rewritten = []
    for line in lines:
        stripped = line.strip().removeprefix('export ')
        key = stripped.split('=', 1)[0].strip() if '=' in stripped and not stripped.startswith('#') else None
        if key in updates:
            if key in remaining:
                rewritten.append(f'{key}={json.dumps(str(remaining.pop(key)))}')
        else:
            rewritten.append(line)
    rewritten.extend(f'{key}={json.dumps(str(value))}' for key, value in remaining.items())
    fd, temp = tempfile.mkstemp(prefix='.keys-', dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'w') as stream:
            stream.write('\n'.join(rewritten) + '\n')
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def setup_keys(provider="gemini"):
    if not sys.stdin.isatty():
        raise SystemExit('Run setup-keys in your own Terminal so key input can be hidden.')
    path = ROOT / '.env'
    existing = dotenv_values(path) if path.exists() else {}
    updates = {}
    print('Paste keys into these hidden prompts. Values will not be displayed.')
    if provider not in {'gemini', 'openai'}:
        raise ValueError('Choose gemini or openai')
    key_name = 'GEMINI_API_KEY' if provider == 'gemini' else 'OPENAI_API_KEY'
    model_name = 'GEMINI_MODEL' if provider == 'gemini' else 'OPENAI_MODEL'
    default_model = 'gemini-3.5-flash-lite' if provider == 'gemini' else 'gpt-4o-mini'
    for name, label in [(key_name, f'{provider.title()} API key'), ('LANGSMITH_API_KEY', 'LangSmith personal access token')]:
        value = getpass.getpass(label + (' (Enter keeps existing)' if existing.get(name) else ' (Enter skips)') + ': ').strip()
        if value:
            if any(ch.isspace() for ch in value):
                raise SystemExit('A key contains whitespace. No changes were saved. Paste the key value only.')
            updates[name] = value
    for name, label, fallback in [
        (model_name, f'{provider.title()} model', default_model),
        ('LANGSMITH_PROJECT', 'LangSmith project', 'shramii-voice-agent'),
        ('LANGSMITH_ENDPOINT', 'LangSmith API endpoint for your region', 'https://api.smith.langchain.com'),
        ('LANGSMITH_WORKSPACE_ID', 'LangSmith workspace ID (optional for a PAT default workspace)', ''),
    ]:
        default = existing.get(name) or fallback
        value = input(f'{label} [{default or "leave blank"}]: ').strip()
        updates[name] = value or default
    available = {**existing, **updates}
    updates['SHRAMII_MODEL'] = provider if available.get(key_name) else 'offline'
    updates['LANGSMITH_TRACING'] = 'true' if available.get('LANGSMITH_API_KEY') else 'false'
    updates['SHRAMII_RUNTIME'] = existing.get('SHRAMII_RUNTIME') or 'runtime/credentialed'
    write_env(path, updates)
    print('Saved .env with owner-only permissions. Key values were not printed.')
    print('Run python -m shramii check-apis for configuration status.')
    print('Run python -m shramii check-apis --live for two model requests and private mock traces. Stay within your provider free-tier quota.')


def check_apis(live=False, model_only=False):
    load_dotenv(ROOT / '.env')
    status = {
        'openai_key': bool(os.getenv('OPENAI_API_KEY')),
        'gemini_key': bool(os.getenv('GEMINI_API_KEY') or os.getenv('GOOGLE_API_KEY')),
        'langsmith_key': bool(os.getenv('LANGSMITH_API_KEY')),
        'model_mode': os.getenv('SHRAMII_MODEL', 'offline'),
        'openai_model': os.getenv('OPENAI_MODEL', 'gpt-4o-mini'),
        'gemini_model': os.getenv('GEMINI_MODEL', 'gemini-3.5-flash-lite'),
        'langsmith_project': os.getenv('LANGSMITH_PROJECT', 'shramii-voice-agent'),
        'tracing_enabled': os.getenv('LANGSMITH_TRACING', '').lower() == 'true',
        'workspace_id_configured': bool(os.getenv('LANGSMITH_WORKSPACE_ID')),
    }
    print(json.dumps(status, indent=2))
    if not live:
        print('Configuration checked locally. No API requests were made.')
        return
    mode = status['model_mode']
    model_key_present = (mode == 'gemini' and status['gemini_key']) or (mode == 'openai' and status['openai_key'])
    if not model_key_present or (not model_only and (not status['langsmith_key'] or not status['tracing_enabled'])):
        raise SystemExit('Run setup-keys to choose a hosted provider, set its key and enable LangSmith before the combined live check.')
    from langsmith import Client, tracing_context
    from langchain_core.tracers.langchain import wait_for_all_tracers
    from .graph import Agent
    from .models import CallInput
    from .storage import Store
    from uuid import uuid4
    run_id = uuid4().hex
    store = Store(ROOT / 'runtime' / f'live-check-{run_id}')
    store.seed()
    agent = Agent(store, mode)
    report = {'checked_at': datetime.now(timezone.utc).isoformat(), 'model': status['gemini_model'] if mode == 'gemini' else status['openai_model'], 'model_mode': mode, 'results': []}
    passed = False
    try:
        client = None if model_only else Client(timeout_ms=15000)
        # Read permission is required to verify traces after uploading them.
        if client is not None:
            next(iter(client.list_projects(limit=1)), None)
        examples = [
            ('en', 'v01', 'Fridge is not cooling; near Metro Gate; 09:00-11:00'),
            ('hi', 'v02', 'फ्रिज ठंडा नहीं कर रहा है; पास मंदिर; सुबह 9 से 11'),
        ]
        with tracing_context(enabled=not model_only, client=client, project_name=status['langsmith_project']):
            for language, visit_id, reply in examples:
                state = agent.run(CallInput(visit_id=visit_id, key='1', reply=reply, request_id=f'live-{run_id}-{language}'))
                d = state['details']
                ok = state['decision']['status'] == 'confirmed' and all([d['appliance_problem'], d['address_landmark'], d['preferred_slot'] == '09:00-11:00']) and not state.get('error')
                report['results'].append({'language': language, 'passed': ok, 'details': d, 'decision': state['decision'], 'error': state.get('error')})
        if client is not None:
            wait_for_all_tracers()
            client.flush()
        passed = all(row['passed'] for row in report['results'])
        for row in report['results']:
            if row.get('error'):
                row['help'] = REMEDIES.get(row['error'], 'Check the provider account, model access and quota.')
        report['passed'] = passed
        report['langsmith_upload_requested'] = not model_only
        report['note'] = 'Run trace-demo next to verify successful and failed remote trace readback and obtain URLs.'
    except Exception as exc:
        # Provider error messages can contain request information. Print a fixed category and remedy.
        category = type(exc).__name__
        report.update(passed=False, error=category, help=REMEDIES.get(category, 'Check account access, API endpoint, model availability and connectivity.'))
    finally:
        agent.close()
        store.close()
        (ROOT / 'artifacts/live-api-check.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not passed:
        raise SystemExit(1)
