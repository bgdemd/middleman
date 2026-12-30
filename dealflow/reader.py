"""Read whole web pages and search the web, for the daily lead search.

Adapted from Agent Reach (https://github.com/Panniantong/agent-reach, MIT, see third_party/agent-reach/LICENSE):
pages come through Jina Reader and searches through Exa's hosted endpoint. Neither needs a key or a login.
Only the address or the search words are sent, so never put anyone's private details in them.
"""
import ipaddress
import json
import re
import urllib.request
from urllib.parse import urlsplit

JINA, EXA = "https://r.jina.ai/", "https://mcp.exa.ai/mcp"
MAX_BYTES = 5 * 1024 * 1024
BLOCKED = re.compile(r"title: just a moment\.\.\.|## performing security verification|title: attention required! \| cloudflare", re.I)


def public_url(url):
    p = urlsplit(url.strip())
    name = (p.hostname or "").lower()
    try:
        literal = ipaddress.ip_address(name)
    except ValueError:
        literal = None
    if p.scheme not in ("http", "https") or p.username or "." not in name or literal or name.endswith((".local", ".internal", ".lan")):
        raise ValueError(f"not a public web address: {url!r}")
    return p.geturl()


def _fetch(request, timeout):
    with urllib.request.urlopen(request, timeout=timeout) as r:
        body = r.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError("page is too large")
    return body.decode("utf-8", errors="replace")


def parse_page(text):
    """The page text, or an error if the site refused or the page is missing."""
    head, _, body = text.partition("Markdown Content:")
    missing = re.search(r"^Warning: Target URL returned error (\d{3})\b", head, re.M)
    if missing:
        raise ValueError(f"the page answered HTTP {missing[1]}")
    if BLOCKED.search(text[:4096]):
        raise ValueError("the site asked for a security check, so it was not read")
    return (body or text).strip()


def read(url, timeout=40):
    return parse_page(_fetch(urllib.request.Request(JINA + public_url(url), headers={"Accept": "text/plain", "User-Agent": "Mozilla/5.0"}), timeout))


def parse_search(raw):
    lines = [x[5:].strip() for x in raw.splitlines() if x.startswith("data:")] or [raw]
    msg = json.loads(lines[-1])
    result = msg.get("result") or {}
    text = "\n".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
    if "error" in msg or result.get("isError"):
        raise ValueError(f"search failed: {str(msg.get('error') or text)[:200]}")
    return text


def search(query, limit=10, timeout=40):
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "web_search_exa", "arguments": {"query": query, "objective": query, "numResults": limit}}}
    return parse_search(_fetch(urllib.request.Request(EXA, json.dumps(call).encode(), {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}), timeout))
