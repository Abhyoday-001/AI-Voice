import json
import os
import stat
import pytest
from dotenv import dotenv_values
from shramii.credentials import write_env, setup_keys, check_apis


def test_env_atomic_private_preserves_existing_values(tmp_path):
    path = tmp_path / '.env'
    path.write_text('# Existing configuration\nOPENAI_API_KEY=previous\nCUSTOM_SETTING=kept\nOPENAI_API_KEY=duplicate\n')
    write_env(path, {'OPENAI_API_KEY': "fake-test-only$'value", 'LANGSMITH_PROJECT': 'demo project'})
    values = dotenv_values(path)
    assert values['OPENAI_API_KEY'] == "fake-test-only$'value"
    assert values['CUSTOM_SETTING'] == 'kept'
    assert values['LANGSMITH_PROJECT'] == 'demo project'
    assert path.read_text().count('OPENAI_API_KEY=') == 1
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not list(tmp_path.glob('.keys-*'))


def test_env_refuses_symlink(tmp_path):
    target = tmp_path / 'other'
    target.write_text('untouched')
    path = tmp_path / '.env'
    path.symlink_to(target)
    with pytest.raises(ValueError, match='regular file'):
        write_env(path, {'OPENAI_API_KEY': 'fake-test-only'})
    assert target.read_text() == 'untouched'


def test_setup_requires_private_terminal(monkeypatch):
    import shramii.credentials as module
    monkeypatch.setattr(module.sys.stdin, 'isatty', lambda: False)
    with pytest.raises(SystemExit, match='own Terminal'):
        setup_keys()


def test_configuration_does_not_print_secrets(monkeypatch, capsys):
    import shramii.credentials as module
    monkeypatch.setattr(module, 'load_dotenv', lambda *args, **kwargs: None)
    monkeypatch.setenv('OPENAI_API_KEY', 'fake-openai-secret-test-only')
    monkeypatch.setenv('LANGSMITH_API_KEY', 'fake-langsmith-secret-test-only')
    check_apis()
    out = capsys.readouterr().out
    assert 'fake-openai' not in out and 'fake-langsmith' not in out
    assert 'No API requests were made' in out


def test_trace_demo_respects_model_and_validates_outcomes(tmp_path, monkeypatch, capsys):
    import shramii.cli as cli
    import langsmith
    import langsmith.run_helpers
    import langchain_core.tracers.langchain
    from types import SimpleNamespace
    from contextlib import nullcontext
    monkeypatch.setenv('LANGSMITH_TRACING', 'true')
    monkeypatch.setenv('LANGSMITH_API_KEY', 'fake-test-only')
    monkeypatch.setenv('SHRAMII_MODEL', 'openai')
    (tmp_path / 'artifacts').mkdir()
    monkeypatch.setattr(cli, 'ROOT', tmp_path)
    monkeypatch.setattr(langsmith, 'traceable', lambda **kwargs: lambda fn: fn)
    monkeypatch.setattr(langsmith, 'tracing_context', lambda **kwargs: nullcontext())
    monkeypatch.setattr(langsmith.run_helpers, 'get_current_run_tree', lambda: SimpleNamespace(id='fake-run'))
    monkeypatch.setattr(langchain_core.tracers.langchain, 'wait_for_all_tracers', lambda: None)
    class Client:
        reads = 0
        def flush(self): pass
        def read_run(self, run_id):
            self.reads += 1
            return SimpleNamespace(error=None if self.reads == 1 else 'Intentional failure')
        def get_run_url(self, run): return 'https://example.invalid/mock-trace'
    class Agent:
        def __init__(self, store, mode): assert mode == 'openai'
        def run(self, call):
            if call.inject_failure:
                return {'error': 'TimeoutError', 'decision': {'human_handoff': True}}
            return {'decision': {'status': 'confirmed'}}
        def close(self): pass
    class Store:
        def __init__(self, path): pass
        def seed(self): pass
        def close(self): pass
    monkeypatch.setattr(langsmith, 'Client', Client)
    monkeypatch.setattr(cli, 'Agent', Agent)
    monkeypatch.setattr(cli, 'Store', Store)
    cli.trace_demo()
    report = json.loads((tmp_path / 'artifacts/langsmith-traces.json').read_text())
    assert [x['model_mode'] for x in report] == ['openai', 'openai']
    assert report[0]['error'] is None and report[1]['error']


def test_setup_gemini_hidden_key_prompts(tmp_path, monkeypatch, capsys):
    import shramii.credentials as module
    monkeypatch.setattr(module, 'ROOT', tmp_path)
    (tmp_path / '.env').write_text('SHRAMII_MODEL=offline\n')
    monkeypatch.setattr(module.sys.stdin, 'isatty', lambda: True)
    keys = iter(['fake-gemini-test-only', 'fake-langsmith-test-only'])
    monkeypatch.setattr(module.getpass, 'getpass', lambda prompt: next(keys))
    monkeypatch.setattr('builtins.input', lambda prompt: '')
    setup_keys('gemini')
    values = dotenv_values(tmp_path / '.env')
    assert values['SHRAMII_MODEL'] == 'gemini'
    assert values['GEMINI_API_KEY'] == 'fake-gemini-test-only'
    assert values['GEMINI_MODEL'] == 'gemini-3.5-flash-lite'
    assert values['LANGSMITH_TRACING'] == 'true'
    assert 'fake-gemini' not in capsys.readouterr().out


def test_gemini_structured_output_and_safety_guards(monkeypatch):
    import langchain_google_genai
    from langchain_core.runnables import RunnableLambda
    from shramii.extraction import Extractor
    from shramii.models import Details
    seen = {}
    class Model:
        def __init__(self, **kwargs): seen.update(kwargs)
        def with_structured_output(self, schema, method):
            assert schema is Details and method == 'json_schema'
            return RunnableLambda(lambda messages: Details(intent='confirm'))
    monkeypatch.setenv('GEMINI_API_KEY', 'fake-gemini-test-only')
    monkeypatch.setattr(langchain_google_genai, 'ChatGoogleGenerativeAI', Model)
    result = Extractor('gemini').extract('Do not call me again. Fridge has a burning smell.', '1')
    assert seen['vertexai'] is False and seen['max_retries'] == 3
    assert seen['model'] == 'gemini-3.5-flash-lite'
    assert result.intent == 'opt_out' and result.urgent


def test_hosted_extraction_rejects_invented_facts(monkeypatch):
    import langchain_google_genai
    from langchain_core.runnables import RunnableLambda
    from shramii.extraction import Extractor
    from shramii.models import Details
    class Model:
        def __init__(self, **kwargs): pass
        def with_structured_output(self, schema, method):
            return RunnableLambda(lambda messages: Details(intent='confirm', appliance_problem='a completely invented problem'))
    monkeypatch.setenv('GEMINI_API_KEY', 'fake-gemini-test-only')
    monkeypatch.setattr(langchain_google_genai, 'ChatGoogleGenerativeAI', Model)
    with pytest.raises(ValueError, match='not grounded'):
        Extractor('gemini').extract('Fridge not cooling; near Metro; 09:00-11:00', '1')
