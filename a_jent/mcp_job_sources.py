"""MCP-backed public job-board acquisition for A-JENT.

Only read-only job search/list tools from configured MCP servers are called.
Resume text and account data are never sent to external MCP providers.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

log = logging.getLogger("agent.mcp_jobs")

# Process-local diagnostics. This records only connectivity metadata, never secrets.
_LAST_MCP_CHECK: dict[str, Any] = {
    "connection_verified": False,
    "connection_status": "not_checked",
    "last_checked_at": None,
    "successful_tool_calls": 0,
    "discovered_tools": 0,
}

PROVIDERS = {
    "remotive": "Remotive",
    "himalayas": "Himalayas",
    "greenhouse": "Greenhouse",
    "lever": "Lever",
    "ashby": "Ashby",
}
BOARD_PROVIDERS = {"greenhouse", "lever", "ashby"}
SEARCH_VERBS = ("search", "list", "jobs", "postings")
QUERY_KEYS = ("query", "keywords", "search", "term", "role", "job_title", "title")
LOCATION_KEYS = ("location", "country", "region", "where")
BOARD_KEYS = ("company_slug", "board_slug", "board_token", "company", "organization", "slug", "board")
LIMIT_KEYS = ("limit", "per_page", "page_size", "max_results", "count")


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    return default if value is None else value.strip().lower() in {"1", "true", "yes", "on"}


def mcp_status() -> dict[str, Any]:
    """Return safe, non-secret MCP configuration status for health endpoints."""
    enabled = _env_bool("JOBS_MCP_ENABLED", False)
    endpoint = os.getenv("JOBS_MCP_URL", "https://mcp.hjlabs.in/mcp/pack-job-seekers").strip()
    token_set = bool(os.getenv("JOBS_MCP_API_KEY", "").strip())
    valid_endpoint = False
    try:
        parsed = urlparse(endpoint)
        valid_endpoint = (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and not parsed.fragment
        )
    except ValueError:
        pass
    configured = enabled and token_set and valid_endpoint
    return {
        "enabled": enabled,
        "configured": configured,
        "endpoint_configured": valid_endpoint,
        "authentication_configured": token_set,
        "connection_verified": bool(configured and _LAST_MCP_CHECK["connection_verified"]),
        "connection_status": (
            _LAST_MCP_CHECK["connection_status"] if configured else "not_configured"
        ),
        "last_checked_at": _LAST_MCP_CHECK["last_checked_at"],
        "successful_tool_calls": _LAST_MCP_CHECK["successful_tool_calls"],
        "discovered_tools": _LAST_MCP_CHECK["discovered_tools"],
        "providers": list(PROVIDERS.values()),
        "transport": "streamable-http",
    }


def _company_slugs(provider: str) -> list[str]:
    env_name = f"JOBS_MCP_{provider.upper()}_COMPANY_SLUGS"
    raw = os.getenv(env_name, "")
    return list(dict.fromkeys(part.strip() for part in raw.split(",") if part.strip()))[:10]


def _tool_provider(tool: Any) -> str | None:
    name = str(getattr(tool, "name", "") or "").lower()
    title = str(getattr(tool, "title", "") or "").lower()
    description = str(getattr(tool, "description", "") or "").lower()
    for provider in PROVIDERS:
        if provider in name or provider in title or provider in description:
            return provider
    return None


def _tool_schema(tool: Any) -> dict[str, Any]:
    schema = getattr(tool, "inputSchema", None) or getattr(tool, "input_schema", None) or {}
    return schema if isinstance(schema, dict) else {}


def _build_tool_arguments(tool: Any, provider: str, query: str, location: str, slug: str | None) -> dict[str, Any] | None:
    """Build arguments only from advertised schema fields; skip unknown required inputs."""
    schema = _tool_schema(tool)
    properties = schema.get("properties") or {}
    required = schema.get("required") or []
    if not isinstance(properties, dict) or not isinstance(required, list):
        return None

    args: dict[str, Any] = {}
    for raw_key, definition in properties.items():
        key = str(raw_key).lower()
        if any(part in key for part in QUERY_KEYS):
            args[raw_key] = query
        elif any(part in key for part in LOCATION_KEYS):
            args[raw_key] = location
        elif any(part in key for part in LIMIT_KEYS):
            try:
                result_limit = int(os.getenv("JOBS_MCP_RESULT_LIMIT", "50"))
            except (TypeError, ValueError):
                result_limit = 50
            args[raw_key] = max(1, min(result_limit, 100))
        elif key in {"page", "offset"}:
            args[raw_key] = 1 if key == "page" else 0
        elif slug and any(part in key for part in BOARD_KEYS):
            args[raw_key] = slug

    if any(key not in args for key in required):
        return None
    if provider in BOARD_PROVIDERS and slug is None and any(
        any(part in str(key).lower() for part in BOARD_KEYS) for key in required
    ):
        return None
    return args


def _decode_payload(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            return json.loads(stripped)
        except (TypeError, ValueError):
            return None
    return None


def _records_from_payload(payload: Any) -> list[dict[str, Any]]:
    """Unwrap common MCP/API envelopes without treating arbitrary text as jobs."""
    payload = _decode_payload(payload)
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    for key in ("jobs", "postings", "results", "listings", "data", "items"):
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
        if isinstance(value, dict):
            nested = _records_from_payload(value)
            if nested:
                return nested
    if any(key in payload for key in ("title", "job_title", "position", "text")):
        return [payload]
    return []


def _first(item: dict[str, Any], *keys: str, default: Any = "") -> Any:
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
    return default


def _clean_text(value: Any, limit: int = 4000) -> str:
    if isinstance(value, dict):
        value = value.get("name") or value.get("label") or value.get("value") or ""
    if isinstance(value, list):
        value = ", ".join(str(part) for part in value[:10])
    text = re.sub(r"<[^>]*>", " ", str(value or ""))
    return re.sub(r"\s+", " ", text).strip()[:limit]


def normalize_mcp_job(item: dict[str, Any], provider: str) -> dict[str, str] | None:
    """Convert provider-specific MCP records to A-JENT's standard job contract."""
    title = _clean_text(_first(item, "title", "job_title", "position", "text", "name"), 240)
    url = _clean_text(_first(
        item, "url", "job_url", "absolute_url", "hostedUrl",
        "application_url", "applicationLink", "apply_url", "link"
    ), 1000)
    if not title or not url:
        return None
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    company = _clean_text(_first(
        item, "company", "company_name", "companyName", "employer", "organization"
    ), 200)
    location = _clean_text(_first(
        item, "location", "candidate_required_location", "location_name", "job_location"
    ), 240)
    description = _clean_text(_first(
        item, "description", "description_text", "descriptionPlain",
        "content", "jobDescription", "summary"
    ), 4000)
    posted_at = _clean_text(_first(
        item, "posted_at", "created_at", "published_at", "publication_date",
        "pubDate", "updated_at", "date"
    ), 100)
    raw_id = _clean_text(_first(item, "id", "job_id", "posting_id", "slug", "guid"), 200)
    stable_id = raw_id or hashlib.sha256(url.encode("utf-8")).hexdigest()[:20]
    return {
        "id": f"mcp_{provider}_{stable_id}",
        "title": title,
        "company": company,
        "url": url,
        "location": location,
        "description": description,
        "source": PROVIDERS[provider] + " (MCP)",
        "posted_at": posted_at,
    }


def _result_records(result: Any) -> list[dict[str, Any]]:
    structured = getattr(result, "structuredContent", None) or getattr(result, "structured_content", None)
    records = _records_from_payload(structured)
    if records:
        return records
    records = []
    for block in getattr(result, "content", []) or []:
        if getattr(block, "type", "") == "text":
            records.extend(_records_from_payload(getattr(block, "text", "")))
    return records


async def _query_mcp_server(endpoint: str, token: str, query: str, location: str) -> tuple[list[dict[str, str]], dict[str, int], int, int]:
    # Imported lazily so installations without MCP configured can still run.
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    headers = {"Authorization": f"Bearer {token}"}
    async with streamablehttp_client(
        endpoint,
        headers=headers,
        timeout=30,
        sse_read_timeout=60,
    ) as (read_stream, write_stream, _get_session_id):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            listed = await session.list_tools()
            tools = list(getattr(listed, "tools", []) or [])
            chosen: dict[str, Any] = {}
            for tool in tools:
                provider = _tool_provider(tool)
                name = str(getattr(tool, "name", "") or "").lower()
                if not provider or not any(verb in name for verb in SEARCH_VERBS):
                    continue
                if any(blocked in name for blocked in ("delete", "create", "update", "apply", "save", "track")):
                    continue
                current = chosen.get(provider)
                if current is None or ("search" in name and "search" not in str(getattr(current, "name", "")).lower()):
                    chosen[provider] = tool

            jobs: list[dict[str, str]] = []
            successful_tool_calls = 0
            counts = {name: 0 for name in PROVIDERS.values()}
            for provider, tool in chosen.items():
                slugs = _company_slugs(provider) if provider in BOARD_PROVIDERS else [None]
                if provider in BOARD_PROVIDERS and not slugs:
                    continue
                for slug in slugs:
                    arguments = _build_tool_arguments(tool, provider, query, location, slug)
                    if arguments is None:
                        log.info("Skipping MCP job tool with unsupported required arguments: %s", getattr(tool, "name", "unknown"))
                        continue
                    try:
                        result = await session.call_tool(str(tool.name), arguments)
                        if getattr(result, "isError", False):
                            log.warning("MCP job tool returned an error: %s", tool.name)
                            continue
                        successful_tool_calls += 1
                        for record in _result_records(result):
                            normalized = normalize_mcp_job(record, provider)
                            if normalized:
                                jobs.append(normalized)
                                counts[PROVIDERS[provider]] += 1
                    except Exception as exc:
                        log.warning("MCP job tool failed (%s): %s", tool.name, type(exc).__name__)
            return jobs, counts, successful_tool_calls, len(chosen)


def fetch_mcp_jobs() -> tuple[list[dict[str, str]], dict[str, int]]:
    """Fetch public job listings through configured MCP tools; safe empty fallback."""
    status = mcp_status()
    if not status["enabled"]:
        return [], {}
    empty_counts = {name: 0 for name in PROVIDERS.values()}
    if not status["configured"]:
        log.warning("JOBS_MCP_ENABLED is true but JOBS_MCP_URL/API key is not configured correctly.")
        return [], empty_counts

    endpoint = os.getenv("JOBS_MCP_URL", "https://mcp.hjlabs.in/mcp/pack-job-seekers").strip()
    token = os.getenv("JOBS_MCP_API_KEY", "").strip()
    query = os.getenv("JOBS_MCP_QUERY", "software engineer").strip() or "software engineer"
    location = os.getenv("JOBS_MCP_LOCATION", "India").strip() or "India"
    checked_at = datetime.now(timezone.utc).isoformat()
    try:
        jobs, counts, successful_calls, discovered_tools = asyncio.run(
            _query_mcp_server(endpoint, token, query, location)
        )
        verified = successful_calls > 0
        _LAST_MCP_CHECK.update({
            "connection_verified": verified,
            "connection_status": "connected" if verified else (
                "no_successful_tool_calls" if discovered_tools else "no_supported_tools"
            ),
            "last_checked_at": checked_at,
            "successful_tool_calls": successful_calls,
            "discovered_tools": discovered_tools,
        })
        return jobs, counts
    except Exception as exc:
        _LAST_MCP_CHECK.update({
            "connection_verified": False,
            "connection_status": "connection_failed",
            "last_checked_at": checked_at,
            "successful_tool_calls": 0,
            "discovered_tools": 0,
        })
        log.warning("MCP job discovery connection failed: %s", type(exc).__name__)
        return [], empty_counts
