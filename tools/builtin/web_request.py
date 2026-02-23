"""HTTP request tool."""

from __future__ import annotations

import json
import urllib.request
import urllib.error
from typing import Any

from tools.base import Tool, ToolCategory, ToolParam, ToolResult, ToolSpec


class WebRequestTool(Tool):
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="web_request",
            description="Make HTTP requests (GET, POST, PUT, DELETE).",
            category=ToolCategory.WEB,
            parameters=[
                ToolParam(name="url", type="string", description="URL to request"),
                ToolParam(name="method", type="string", description="HTTP method", required=False),
                ToolParam(name="headers", type="string", description="JSON-encoded headers dict", required=False),
                ToolParam(name="body", type="string", description="Request body", required=False),
            ],
        )

    def execute(self, **kwargs: Any) -> ToolResult:
        url = kwargs.get("url", "")
        if not url:
            return ToolResult(success=False, error="url is required")

        method = kwargs.get("method", "GET").upper()
        headers_str = kwargs.get("headers", "{}")
        body = kwargs.get("body")

        try:
            headers = json.loads(headers_str) if headers_str else {}
        except json.JSONDecodeError:
            return ToolResult(success=False, error="Invalid JSON in headers")

        try:
            data = body.encode() if body else None
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=30) as resp:
                content = resp.read().decode(errors="replace")
                return ToolResult(
                    success=True,
                    output=content[:50_000],  # cap output size
                    data={"status": resp.status, "headers": dict(resp.headers)},
                )
        except urllib.error.HTTPError as e:
            return ToolResult(
                success=False,
                error=f"HTTP {e.code}: {e.reason}",
                data={"status": e.code},
            )
        except Exception as e:
            return ToolResult(success=False, error=str(e))
