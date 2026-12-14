"""Tests for deterministic agent planning and context privacy."""
from a_jent.agent_runtime import AgentRouter, TaskPlanner
from a_jent.llm_client import LLMError


def test_discovery_route_requires_explicit_confirmation():
    plan = TaskPlanner().plan("Discover entry-level Python jobs")
    assert plan["agent"] == "discovery"
    assert plan["requires_confirmation"] is True
    assert plan["execution"] == "advisory_only"


def test_resume_route():
    assert TaskPlanner().plan("Review my resume skills")["agent"] == "resume"


def test_matching_route_precedes_discovery_for_combined_request():
    plan = TaskPlanner().plan("Find jobs matching my resume and score my fit")
    assert plan["agent"] == "matching"


def test_explanation_route():
    assert TaskPlanner().plan("Explain why this job matches")["agent"] == "explanation"


def test_general_chat_route():
    plan = TaskPlanner().plan("What can A-JENT do?")
    assert plan["agent"] == "orchestrator"
    assert plan["requires_confirmation"] is False


def test_router_context_excludes_identity_and_unknown_fields():
    safe = AgentRouter._safe_context({
        "user_id": "private-user-id",
        "resume_summary": {"skills": ["Python"]},
        "api_key": "must-not-be-forwarded",
        "debug": "not a domain fact",
    })
    assert safe == {"resume_summary": {"skills": ["Python"]}}



def test_router_returns_safe_message_when_llama_provider_is_unavailable():
    class BrokenClient:
        configured = True

        def chat(self, messages):
            raise LLMError("provider timeout")

    router = AgentRouter()
    router.client = BrokenClient()
    result = router.run("Explain this job match")
    assert "temporarily unavailable" in result.answer
    assert result.data["llm_error"] == "provider timeout"
    assert result.data["llm_configured"] is True
