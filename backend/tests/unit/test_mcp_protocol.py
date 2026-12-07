from app.mcp.protocol import parse_mcp_http_body, tool_result_payload


def test_parse_json_rpc_body():
    body = '{"jsonrpc":"2.0","id":1,"result":{"tools":[{"name":"list_inboxes"}]}}'
    parsed = parse_mcp_http_body("application/json", body)
    assert parsed["result"]["tools"][0]["name"] == "list_inboxes"


def test_parse_sse_body():
    body = 'event: message\ndata: {"jsonrpc":"2.0","id":2,"result":{"ok":true}}\n\n'
    parsed = parse_mcp_http_body("text/event-stream", body)
    assert parsed["result"]["ok"] is True


def test_tool_result_prefers_structured_content():
    payload = tool_result_payload({"structuredContent": {"inboxId": "a@agentmail.to"}, "content": []})
    assert payload["inboxId"] == "a@agentmail.to"
