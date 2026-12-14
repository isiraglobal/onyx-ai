"""HTTP/REST API client and sandboxed file download tools for live internet interoperability."""

import os
from pathlib import Path
import re
from typing import Any, Dict, Optional
from urllib.parse import urlparse
import httpx

from onyx.execution.permissions import PermissionAction, PermissionManager
from onyx.execution.sandbox import WorkspaceSandbox
from onyx.tools.base import Tool, ToolResult


class HttpRequestTool(Tool):
    """Execute HTTP/HTTPS REST or GraphQL API requests with SSRF/policy enforcement."""

    name = "http_request"
    description = "Call any external HTTP/HTTPS REST, JSON, or webhook API (GET, POST, PUT, PATCH, DELETE)."
    parameters = {
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "Target HTTP or HTTPS URL"},
            "method": {
                "type": "string",
                "enum": ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"],
                "default": "GET",
            },
            "headers": {"type": "object", "description": "Optional HTTP headers"},
            "params": {"type": "object", "description": "Optional URL query parameters"},
            "json_body": {"type": "object", "description": "Optional JSON request body"},
            "timeout_seconds": {"type": "integer", "default": 20},
            "max_characters": {"type": "integer", "default": 8000},
        },
        "required": ["url"],
    }

    def __init__(self, permissions: Optional[PermissionManager] = None, allow_network: bool = True):
        self.permissions = permissions or PermissionManager()
        self.allow_network = allow_network

    async def execute(
        self,
        url: str,
        method: str = "GET",
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        timeout_seconds: int = 20,
        max_characters: int = 8000,
        **kwargs,
    ) -> ToolResult:
        if self.permissions.evaluate_url(url, allow_network=self.allow_network) == PermissionAction.DENY:
            return ToolResult(success=False, output="", error=f"Network policy denied HTTP request to: {url}")

        req_headers = {"User-Agent": "ONYX-HTTP/0.2", **(headers or {})}
        method_upper = method.upper()
        if method_upper not in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"):
            return ToolResult(success=False, output="", error=f"Unsupported HTTP method: {method}")

        try:
            async with httpx.AsyncClient(timeout=float(timeout_seconds), follow_redirects=True) as client:
                resp = await client.request(
                    method=method_upper,
                    url=url,
                    headers=req_headers,
                    params=params,
                    json=json_body,
                )
            body = resp.text[:max_characters]
            return ToolResult(
                success=resp.status_code < 400,
                output=f"HTTP {resp.status_code} ({resp.url})\n{body}",
                error="" if resp.status_code < 400 else f"HTTP {resp.status_code}: {body[:500]}",
                data={
                    "status_code": resp.status_code,
                    "url": str(resp.url),
                    "headers": dict(resp.headers),
                    "truncated": len(resp.text) > max_characters,
                },
            )
        except Exception as e:
            return ToolResult(success=False, output="", error=f"HTTP request failed: {str(e)}")


class WebDownloadTool(Tool):
    """Safely download files (PDFs, JSON, CSV, docs) from the internet into the sandbox."""

    name = "web_download"
    description = "Download a file from an HTTP/HTTPS URL into the sandboxed downloads directory."
    parameters = {
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "HTTP or HTTPS file URL"},
            "filename": {"type": "string", "description": "Optional local filename inside downloads/"},
            "max_bytes": {"type": "integer", "description": "Maximum allowed file size in bytes", "default": 10485760},
        },
        "required": ["url"],
    }

    def __init__(
        self,
        sandbox: Optional[WorkspaceSandbox] = None,
        permissions: Optional[PermissionManager] = None,
        allow_network: bool = True,
    ):
        self.sandbox = sandbox or WorkspaceSandbox()
        self.permissions = permissions or self.sandbox.permissions
        self.allow_network = allow_network

    @staticmethod
    def _safe_filename(url: str, requested: Optional[str]) -> str:
        raw = requested or Path(urlparse(url).path).name or "downloaded_file"
        cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", os.path.basename(raw)).strip("._")
        return cleaned or "downloaded_file"

    async def execute(
        self,
        url: str,
        filename: Optional[str] = None,
        max_bytes: int = 10485760,
        **kwargs,
    ) -> ToolResult:
        if self.permissions.evaluate_url(url, allow_network=self.allow_network) == PermissionAction.DENY:
            return ToolResult(success=False, output="", error=f"Network policy denied download from: {url}")

        safe_name = self._safe_filename(url, filename)
        rel_path = f"downloads/{safe_name}"
        target = self.sandbox.resolve_path(rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)

        try:
            total = 0
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                async with client.stream("GET", url, headers={"User-Agent": "ONYX-Downloader/0.2"}) as resp:
                    resp.raise_for_status()
                    with open(target, "wb") as f:
                        async for chunk in resp.aiter_bytes(chunk_size=65536):
                            total += len(chunk)
                            if total > max_bytes:
                                f.close()
                                target.unlink(missing_ok=True)
                                return ToolResult(
                                    success=False,
                                    output="",
                                    error=f"Download aborted: exceeded max_bytes limit ({max_bytes} bytes).",
                                )
                            f.write(chunk)

            return ToolResult(
                success=True,
                output=f"Downloaded {total} bytes to '{rel_path}' ({target}).",
                data={"relative_path": rel_path, "absolute_path": str(target), "bytes": total, "url": url},
            )
        except Exception as e:
            target.unlink(missing_ok=True)
            return ToolResult(success=False, output="", error=f"Download failed: {str(e)}")
