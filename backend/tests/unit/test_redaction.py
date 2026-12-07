from app.redaction import redact


def test_redacts_api_keys_and_headers():
    payload = {
        "x-api-key": "am_us_secret",
        "note": "Authorization Bearer am_us_secretvalue",
        "nested": {"api_key": "should-hide"},
    }
    redacted = redact(payload)
    assert redacted["x-api-key"] == "[REDACTED]"
    assert redacted["nested"]["api_key"] == "[REDACTED]"
    assert "am_us_secretvalue" not in redacted["note"]
