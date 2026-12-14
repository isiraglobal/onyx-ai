"""Web page reader and structured text/link/JSON extraction tool."""

import html as html_lib
import re
from typing import Dict, List, Optional
from urllib.parse import urljoin
import httpx

from onyx.execution.permissions import PermissionAction, PermissionManager
from onyx.tools.base import Tool, ToolResult


class WebPageReadTool(Tool):
    """Fetches a URL over HTTP/HTTPS and extracts readable text, title, links, or JSON."""

    name = "web_page_read"
    description = "Fetch any web page or document via HTTP/HTTPS and extract clean text, title, links, or JSON."
    parameters = {
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "HTTP or HTTPS URL to read"},
            "max_characters": {"type": "integer", "description": "Maximum characters to return", "default": 8000},
            "include_links": {"type": "boolean", "description": "Include extracted outbound links", "default": False},
        },
        "required": ["url"],
    }

    def __init__(self, permissions: Optional[PermissionManager] = None, allow_network: bool = True):
        self.permissions = permissions or PermissionManager()
        self.allow_network = allow_network

    async def execute(
        self,
        url: str,
        max_characters: int = 8000,
        include_links: bool = False,
        **kwargs,
    ) -> ToolResult:
        if not url.startswith("http://") and not url.startswith("https://"):
            return ToolResult(success=False, output="", error="Invalid URL protocol. Must start with http:// or https://")

        if self.permissions.evaluate_url(url, allow_network=self.allow_network) == PermissionAction.DENY:
            return ToolResult(success=False, output="", error=f"Network policy denied access to URL: {url}")

        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; ONYX/0.2; +https://github.com/isiraglobal/onyx-ai)"
        }

        try:
            async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
                resp = await client.get(url, headers=headers)
                resp.raise_for_status()
                content_type = resp.headers.get("content-type", "").lower()
                raw_text = resp.text

            if "application/json" in content_type or "text/plain" in content_type or "text/markdown" in content_type:
                output = raw_text[:max_characters]
                return ToolResult(
                    success=True,
                    output=output,
                    data={
                        "url": str(resp.url),
                        "status_code": resp.status_code,
                        "content_type": content_type,
                        "truncated": len(raw_text) > max_characters,
                    },
                )

            title_match = re.search(r"<title[^>]*>(.*?)</title>", raw_text, flags=re.DOTALL | re.IGNORECASE)
            title = html_lib.unescape(title_match.group(1)).strip() if title_match else ""

            links: List[str] = []
            if include_links:
                for href, label in re.findall(r'<a[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', raw_text, flags=re.DOTALL | re.IGNORECASE):
                    abs_url = urljoin(str(resp.url), href)
                    lbl = re.sub(r"<[^>]+>", "", html_lib.unescape(label)).strip()
                    if abs_url.startswith("http") and lbl:
                        links.append(f"- [{lbl[:60]}]({abs_url})")
                    if len(links) >= 20:
                        break

            clean = re.sub(r"<(script|style|noscript|svg).*?</\1>", "", raw_text, flags=re.DOTALL | re.IGNORECASE)
            clean = re.sub(r"</(p|div|h[1-6]|li|tr|br|section|article)>", "\n", clean, flags=re.IGNORECASE)
            clean = re.sub(r"<[^>]+>", " ", clean)
            clean = html_lib.unescape(clean)
            clean = re.sub(r"[ \t]+", " ", clean)
            clean = re.sub(r"\n\s*\n+", "\n\n", clean).strip()

            header_prefix = f"# {title}\nSource: {resp.url}\n\n" if title else f"Source: {resp.url}\n\n"
            body = header_prefix + clean
            if include_links and links:
                body += "\n\n## Links\n" + "\n".join(links)

            truncated = body[:max_characters]
            return ToolResult(
                success=True,
                output=truncated,
                data={
                    "url": str(resp.url),
                    "title": title,
                    "status_code": resp.status_code,
                    "truncated": len(body) > max_characters,
                },
            )
        except Exception as e:
            return ToolResult(success=False, output="", error=f"Failed to fetch {url}: {str(e)}")
