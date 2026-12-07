from __future__ import annotations

import json
from typing import Any


class McpProtocolError(RuntimeError):
    pass


def parse_mcp_http_body(content_type: str | None, body: str) -> dict[str, Any]:
    """Parse JSON or SSE MCP responses without altering payload semantics."""
    text = body.strip()
    if not text:
        raise McpProtocolError("Empty MCP response body")

    ctype = (content_type or "").lower()
    if "text/event-stream" in ctype or text.startswith("event:") or "data:" in text[:32]:
        payloads: list[dict[str, Any]] = []
        data_lines: list[str] = []
        for raw_line in text.splitlines():
            line = raw_line.rstrip("\r")
            if line.startswith("data:"):
                data_lines.append(line[5:].lstrip())
            elif line == "" and data_lines:
                payloads.append(json.loads("\n".join(data_lines)))
                data_lines = []
        if data_lines:
            payloads.append(json.loads("\n".join(data_lines)))
        if not payloads:
            raise McpProtocolError("SSE MCP response contained no data frames")
        # Prefer the last JSON-RPC response object that has an id or result/error.
        for item in reversed(payloads):
            if isinstance(item, dict) and ("result" in item or "error" in item or "id" in item):
                return item
        return payloads[-1]

    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise McpProtocolError("MCP JSON response was not an object")
    return parsed


def extract_tool_result(rpc: dict[str, Any]) -> dict[str, Any]:
    if "error" in rpc:
        error = rpc["error"]
        message = error.get("message") if isinstance(error, dict) else str(error)
        raise McpProtocolError(f"MCP JSON-RPC error: {message}")
    result = rpc.get("result")
    if result is None:
        raise McpProtocolError("MCP response missing result")
    if not isinstance(result, dict):
        return {"value": result}
    return result


def tool_result_payload(result: dict[str, Any]) -> Any:
    if result.get("isError"):
        content = result.get("content") or []
        texts = [item.get("text", "") for item in content if isinstance(item, dict)]
        raise McpProtocolError("; ".join(texts) or "MCP tool returned isError")
    if "structuredContent" in result and result["structuredContent"] is not None:
        return result["structuredContent"]
    content = result.get("content") or []
    texts = [item.get("text") for item in content if isinstance(item, dict) and item.get("type") == "text"]
    if len(texts) == 1:
        text = texts[0] or ""
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {"text": text}
    if texts:
        return {"text": "\n".join(t or "" for t in texts)}
    return result
