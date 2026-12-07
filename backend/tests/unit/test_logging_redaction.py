import json
import logging

from app.logging import JsonFormatter


def test_json_logs_redact_secrets():
    record = logging.LogRecord(
        name="lab",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="outbound",
        args=(),
        exc_info=None,
    )
    record.api_key = "am_us_should_not_appear"
    record.authorization = "Bearer am_us_should_not_appear"
    formatted = JsonFormatter().format(record)
    payload = json.loads(formatted)
    assert payload["extra"]["api_key"] == "[REDACTED]"
    assert "am_us_should_not_appear" not in formatted
