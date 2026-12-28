from scripts.export_traces import sanitize


def test_trace_export_removes_credentials_and_account_identifiers(monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY', 'fake-private-value-for-test')
    private_url = '/'.join(['https:', '', 'aws.smith.langchain.com', 'o', 'test-account', 'projects', 'p', 'test-project', 'r', 'test-run'])
    result = sanitize({
        'run_id':'11111111-2222-3333-4444-555555555555',
        'metadata':{'account':'private-workspace'},
        'inputs':{'request_id':'internal-request','reply':'Fridge not cooling'},
        'outputs':{'url':private_url,
                   'message':'fake-private-value-for-test',
                   'reference':'11111111-2222-3333-4444-555555555555'},
        '__interrupt__':'internal-state',
    })
    assert 'run_id' not in result and 'metadata' not in result and '__interrupt__' not in result
    assert result['inputs'] == {'request_id':'sample-request','reply':'Fridge not cooling'}
    assert result['outputs'] == {'url':'[private-url-removed]','message':'[credential-removed]','reference':'redacted-id'}
