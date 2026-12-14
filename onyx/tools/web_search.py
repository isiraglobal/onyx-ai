"""Multi-provider live internet search tool with policy enforcement and reliable fallbacks."""

import html as html_lib
import os
import re
from typing import Dict, List, Optional, Any
from urllib.parse import parse_qs, unquote, urlparse
import httpx

from onyx.execution.permissions import PermissionAction, PermissionManager
from onyx.tools.base import Tool, ToolResult


class WebSearchTool(Tool):
    """Searches the live internet using Tavily, Brave, Serper, DuckDuckGo, or Wikipedia."""

    name = "web_search"
    description = "Search the live internet for documentation, news, APIs, prices, or factual information."
    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "The search query keywords"},
            "num_results": {"type": "integer", "description": "Number of results to retrieve", "default": 5},
        },
        "required": ["query"],
    }

    def __init__(self, permissions: Optional[PermissionManager] = None, allow_network: bool = True):
        self.permissions = permissions or PermissionManager()
        self.allow_network = allow_network

    @staticmethod
    def _clean_html(raw: str) -> str:
        return html_lib.unescape(re.sub(r"<[^>]+>", "", raw)).strip()

    @staticmethod
    def _decode_ddg_url(href: str) -> str:
        if "uddg=" in href:
            parsed = urlparse(href)
            qs = parse_qs(parsed.query)
            if "uddg" in qs and qs["uddg"]:
                return unquote(qs["uddg"][0])
        if href.startswith("//"):
            return "https:" + href
        return href

    async def _search_tavily(self, client: httpx.AsyncClient, query: str, num_results: int) -> List[Dict[str, str]]:
        api_key = os.getenv("TAVILY_API_KEY")
        if not api_key:
            return []
        res = await client.post(
            "https://api.tavily.com/search",
            json={"api_key": api_key, "query": query, "max_results": num_results},
        )
        if res.status_code != 200:
            return []
        items = res.json().get("results", [])
        return [
            {
                "title": i.get("title", ""),
                "url": i.get("url", ""),
                "snippet": i.get("content", ""),
            }
            for i in items[:num_results]
        ]

    async def _search_brave(self, client: httpx.AsyncClient, query: str, num_results: int) -> List[Dict[str, str]]:
        api_key = os.getenv("BRAVE_API_KEY")
        if not api_key:
            return []
        res = await client.get(
            "https://api.search.brave.com/res/v1/web/search",
            headers={"X-Subscription-Token": api_key, "Accept": "application/json"},
            params={"q": query, "count": num_results},
        )
        if res.status_code != 200:
            return []
        items = res.json().get("web", {}).get("results", [])
        return [
            {
                "title": i.get("title", ""),
                "url": i.get("url", ""),
                "snippet": i.get("description", ""),
            }
            for i in items[:num_results]
        ]

    async def _search_serper(self, client: httpx.AsyncClient, query: str, num_results: int) -> List[Dict[str, str]]:
        api_key = os.getenv("SERPER_API_KEY")
        if not api_key:
            return []
        res = await client.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": query, "num": num_results},
        )
        if res.status_code != 200:
            return []
        items = res.json().get("organic", [])
        return [
            {
                "title": i.get("title", ""),
                "url": i.get("link", ""),
                "snippet": i.get("snippet", ""),
            }
            for i in items[:num_results]
        ]

    async def _search_ddg_html(self, client: httpx.AsyncClient, query: str, num_results: int) -> List[Dict[str, str]]:
        headers = {
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36"
        }
        resp = await client.post("https://html.duckduckgo.com/html/", data={"q": query}, headers=headers)
        if resp.status_code != 200:
            return []
        text = resp.text
        links = re.findall(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', text, flags=re.DOTALL)
        snippets = re.findall(r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>', text, flags=re.DOTALL)
        results: List[Dict[str, str]] = []
        for idx, (href, raw_title) in enumerate(links[:num_results]):
            snippet = self._clean_html(snippets[idx]) if idx < len(snippets) else ""
            results.append(
                {
                    "title": self._clean_html(raw_title),
                    "url": self._decode_ddg_url(href),
                    "snippet": snippet,
                }
            )
        if not results and snippets:
            for s in snippets[:num_results]:
                results.append({"title": "Search Result", "url": "", "snippet": self._clean_html(s)})
        return results

    async def _search_ddg_instant(self, client: httpx.AsyncClient, query: str, num_results: int) -> List[Dict[str, str]]:
        resp = await client.get(
            "https://api.duckduckgo.com/",
            params={"q": query, "format": "json", "no_html": 1, "skip_disambig": 1},
        )
        if resp.status_code != 200:
            return []
        data = resp.json()
        results: List[Dict[str, str]] = []
        if data.get("AbstractText"):
            results.append(
                {
                    "title": data.get("Heading") or query,
                    "url": data.get("AbstractURL", ""),
                    "snippet": data["AbstractText"],
                }
            )
        for topic in data.get("RelatedTopics", []):
            if len(results) >= num_results:
                break
            if isinstance(topic, dict) and topic.get("Text"):
                results.append(
                    {
                        "title": topic.get("Text", "")[:80],
                        "url": topic.get("FirstURL", ""),
                        "snippet": topic.get("Text", ""),
                    }
                )
        return results[:num_results]

    async def _search_wikipedia(self, client: httpx.AsyncClient, query: str, num_results: int) -> List[Dict[str, str]]:
        resp = await client.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": query,
                "srlimit": num_results,
                "format": "json",
            },
        )
        if resp.status_code != 200:
            return []
        hits = resp.json().get("query", {}).get("search", [])
        return [
            {
                "title": h.get("title", ""),
                "url": f"https://en.wikipedia.org/wiki/{h.get('title', '').replace(' ', '_')}",
                "snippet": self._clean_html(h.get("snippet", "")),
            }
            for h in hits[:num_results]
        ]

    async def execute(self, query: str, num_results: int = 5, **kwargs) -> ToolResult:
        if not self.allow_network or not self.permissions.allow_outbound_http:
            return ToolResult(
                success=False,
                output="",
                error="Network access is disabled by execution/permissions policy.",
            )

        providers = [
            ("tavily", self._search_tavily),
            ("brave", self._search_brave),
            ("serper", self._search_serper),
            ("duckduckgo", self._search_ddg_html),
            ("duckduckgo_instant", self._search_ddg_instant),
            ("wikipedia", self._search_wikipedia),
        ]

        last_err: Optional[str] = None
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            for provider_name, fn in providers:
                try:
                    results = await fn(client, query, num_results)
                    if results:
                        lines = []
                        for i, item in enumerate(results, 1):
                            url_part = f" ({item['url']})" if item.get("url") else ""
                            lines.append(f"{i}. {item.get('title', 'Result')}{url_part}\n   {item.get('snippet', '')}")
                        return ToolResult(
                            success=True,
                            output="\n\n".join(lines),
                            data={
                                "query": query,
                                "provider": provider_name,
                                "count": len(results),
                                "results": results,
                            },
                        )
                except Exception as exc:
                    last_err = str(exc)
                    continue

        return ToolResult(
            success=True,
            output=f"No live web results returned for '{query}'.{f' Last error: {last_err}' if last_err else ''}",
            data={"query": query, "count": 0, "offline_fallback": True},
        )
