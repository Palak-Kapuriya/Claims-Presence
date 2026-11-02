from scripts.sprint15_secret_scan import scan_text

def test_scanner_detects_credential_shapes_without_echoing_values():
    value='sk-'+'a'*40
    rows=scan_text('public text\n'+value)
    assert rows==[{'rule':'provider_key_shape','line':2}]
    assert value not in str(rows)
    jwt='eyJ'+'a'*20+'.'+'b'*20+'.'+'c'*30
    assert scan_text(jwt)==[{'rule':'jwt_shape','line':1}]

def test_non_credentials_and_runtime_synthetic_gate_expressions_are_not_findings():
    assert scan_text("key='synthetic-unused'; token=issue_token(subject); sha256='"+'f'*64+"'")==[]
