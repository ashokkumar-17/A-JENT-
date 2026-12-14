"""Unit tests for the public job-platform MCP adapter."""
from types import SimpleNamespace
from unittest.mock import patch

from a_jent import job_sources
from a_jent import mcp_job_sources as mcp


def test_normalize_mcp_job_maps_provider_record_to_existing_contract():
    job = mcp.normalize_mcp_job(
        {
            "id": "abc-123",
            "title": "Junior Python Engineer",
            "company_name": "Example Labs",
            "job_url": "https://jobs.example.test/abc-123",
            "location": {"name": "Hyderabad, India"},
            "description": "<p>Python and Flask development</p>",
            "published_at": "2026-12-01",
        },
        "greenhouse",
    )

    assert job == {
        "id": "mcp_greenhouse_abc-123",
        "title": "Junior Python Engineer",
        "company": "Example Labs",
        "url": "https://jobs.example.test/abc-123",
        "location": "Hyderabad, India",
        "description": "Python and Flask development",
        "source": "Greenhouse (MCP)",
        "posted_at": "2026-12-01",
    }


def test_normalize_mcp_job_rejects_missing_title_or_non_public_url():
    assert mcp.normalize_mcp_job({"url": "https://example.test/job"}, "remotive") is None
    assert mcp.normalize_mcp_job(
        {"title": "Python Developer", "url": "javascript:alert(1)"},
        "remotive",
    ) is None


def test_extract_records_unwraps_structured_job_results():
    assert mcp._records_from_payload({
        "data": {"jobs": [{"title": "Python", "url": "https://example.test/job"}]}
    }) == [{"title": "Python", "url": "https://example.test/job"}]


def test_tool_arguments_follow_advertised_schema_and_require_company_slug():
    tool = SimpleNamespace(inputSchema={
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "location": {"type": "string"},
            "company_slug": {"type": "string"},
            "limit": {"type": "integer"},
        },
        "required": ["query", "company_slug"],
    })

    assert mcp._build_tool_arguments(
        tool, "greenhouse", "data analyst", "India", None
    ) is None
    args = mcp._build_tool_arguments(
        tool, "greenhouse", "data analyst", "India", "acme"
    )
    assert args["query"] == "data analyst"
    assert args["location"] == "India"
    assert args["company_slug"] == "acme"
    assert args["limit"] == 50


def test_mcp_status_never_exposes_api_key():
    with patch.dict("os.environ", {
        "JOBS_MCP_ENABLED": "true",
        "JOBS_MCP_URL": "https://mcp.example.test/mcp",
        "JOBS_MCP_API_KEY": "do-not-return-this",
    }, clear=False):
        status = mcp.mcp_status()

    assert status["configured"] is True
    assert status["authentication_configured"] is True
    assert "do-not-return-this" not in repr(status)


def test_disabled_mcp_does_not_attempt_network_connection():
    with patch.dict("os.environ", {"JOBS_MCP_ENABLED": "false"}, clear=False):
        jobs, counts = mcp.fetch_mcp_jobs()
    assert jobs == []
    assert counts == {}


def test_job_acquisition_uses_mcp_for_supported_platforms_when_enabled():
    mcp_job = {
        "id": "mcp_remotive_1",
        "title": "Python Engineer",
        "company": "Example",
        "url": "https://example.test/job/1",
        "location": "Remote",
        "description": "Python",
        "source": "Remotive (MCP)",
        "posted_at": "",
    }
    with patch.object(job_sources, "mcp_status", return_value={"enabled": True, "configured": True}), \
         patch.object(job_sources, "fetch_mcp_jobs", return_value=(
             [mcp_job],
             {"Remotive": 1, "Himalayas": 0, "Greenhouse": 0, "Lever": 0, "Ashby": 0},
         )), \
         patch.object(job_sources, "fetch_remoteok", return_value=[]), \
         patch.object(job_sources, "fetch_arbeitnow", return_value=[]), \
         patch.object(job_sources, "fetch_jobicy", return_value=[]), \
         patch.object(job_sources, "fetch_hn_whoishiring", return_value=[]), \
         patch.object(job_sources, "fetch_wwr_rss", return_value=[]), \
         patch.object(job_sources, "fetch_linkedin_rss", return_value=[]), \
         patch.object(job_sources, "fetch_himalayas") as himalayas, \
         patch.object(job_sources, "fetch_remotive") as remotive, \
         patch.object(job_sources, "fetch_greenhouse") as greenhouse, \
         patch.object(job_sources, "fetch_lever") as lever, \
         patch.object(job_sources, "fetch_browser_sources", return_value=([], {})):
        jobs, counts = job_sources.fetch_all_sources(
            greenhouse_slugs=["acme"],
            lever_slugs=["example"],
            browser_enabled=False,
        )

    assert jobs == [mcp_job]
    assert counts["Remotive"] == 1
    himalays.assert_not_called()
    remotive.assert_not_called()
    greenhouse.assert_not_called()
    lever.assert_not_called()



def test_mcp_enabled_but_unconfigured_uses_public_http_adapters():
    with patch.object(job_sources, "mcp_status", return_value={"enabled": True, "configured": False}), \
         patch.object(job_sources, "fetch_remoteok", return_value=[{"id": "public"}]) as remoteok, \
         patch.object(job_sources, "fetch_arbeitnow", return_value=[]), \
         patch.object(job_sources, "fetch_jobicy", return_value=[]), \
         patch.object(job_sources, "fetch_hn_whoishiring", return_value=[]), \
         patch.object(job_sources, "fetch_wwr_rss", return_value=[]), \
         patch.object(job_sources, "fetch_linkedin_rss", return_value=[]) as linkedin, \
         patch.object(job_sources, "fetch_himalayas", return_value=[]), \
         patch.object(job_sources, "fetch_remotive", return_value=[]), \
         patch.object(job_sources, "fetch_browser_sources", return_value=([], {})):
        jobs, _ = job_sources.fetch_all_sources(
            greenhouse_slugs=[], lever_slugs=[], browser_enabled=False
        )
    assert jobs == [{"id": "public"}]
    remoteok.assert_called_once()
    linkedin.assert_not_called()


def test_linkedin_compatibility_fetcher_is_disabled():
    assert job_sources.fetch_linkedin_rss() == []


def test_mcp_status_marks_connection_as_unverified_before_a_live_check():
    mcp._LAST_MCP_CHECK.update({
        "connection_verified": False,
        "connection_status": "not_checked",
        "last_checked_at": None,
        "successful_tool_calls": 0,
        "discovered_tools": 0,
    })
    with patch.dict("os.environ", {
        "JOBS_MCP_ENABLED": "true",
        "JOBS_MCP_URL": "https://mcp.example.test/mcp",
        "JOBS_MCP_API_KEY": "test-token",
    }, clear=False):
        status = mcp.mcp_status()
    assert status["configured"] is True
    assert status["connection_verified"] is False
    assert status["connection_status"] == "not_checked"


def test_mcp_status_rejects_embedded_url_credentials():
    with patch.dict("os.environ", {
        "JOBS_MCP_ENABLED": "true",
        "JOBS_MCP_URL": "https://user:password@mcp.example.test/mcp",
        "JOBS_MCP_API_KEY": "test-token",
    }, clear=False):
        assert mcp.mcp_status()["configured"] is False



def test_fetch_mcp_jobs_records_successful_live_tool_call():
    jobs = [{"id": "mcp_remotive_1"}]
    counts = {"Remotive": 1}
    with patch.dict("os.environ", {
        "JOBS_MCP_ENABLED": "true",
        "JOBS_MCP_URL": "https://mcp.example.test/mcp",
        "JOBS_MCP_API_KEY": "test-token",
        "JOBS_MCP_QUERY": "python",
        "JOBS_MCP_LOCATION": "India",
    }, clear=False), patch.object(
        mcp.asyncio, "run", return_value=(jobs, counts, 1, 2)
    ):
        result_jobs, result_counts = mcp.fetch_mcp_jobs()
    status = mcp.mcp_status()
    assert result_jobs == jobs
    assert result_counts == counts
    assert status["connection_verified"] is True
    assert status["connection_status"] == "connected"
    assert status["successful_tool_calls"] == 1
    assert status["discovered_tools"] == 2
    assert status["last_checked_at"]
