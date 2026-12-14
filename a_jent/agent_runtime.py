"""Controlled hybrid-agent runtime for A-JENT.

Llama 3.3 interprets requests and explains results. Existing deterministic
Python services remain authoritative for fetching, parsing, filtering,
matching, persistence, and notifications. This module never performs those
side effects from a chat message.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any

from a_jent.llm_client import LlamaClient, LLMError


@dataclass
class AgentResult:
    agent: str
    answer: str
    data: dict[str, Any]


class TaskPlanner:
    """Small deterministic intent router; it does not ask the LLM to pick tools."""

    # Ordered from most specific intent to broadest intent. Match whole words
    # so e.g. "skills" does not accidentally match unrelated substrings.
    ROUTES = (
        ("explain", "explanation", (
            r"\bwhy\b", r"\bexplain\b", r"\breason(?:s)?\b",
            r"\bimprove\b", r"\bhow did .* match\b",
        )),
        ("match", "matching", (
            r"\bmatch(?:ing)?\b", r"\bsuitable\b", r"\bfit\b",
            r"\bscore\b", r"\brank(?:ing)?\b", r"\bcompare\b",
        )),
        ("resume", "resume", (
            r"\bresume\b", r"\bcv\b", r"\bmy experience\b",
            r"\bmy skills\b", r"\bprofile summary\b",
        )),
        ("discover", "discovery", (
            r"\bfind\b", r"\bdiscover\b", r"\bsearch\b",
            r"\bjobs?\b", r"\binternships?\b", r"\bvacanc(?:y|ies)\b",
        )),
    )

    def plan(self, message: str) -> dict[str, Any]:
        text = " ".join((message or "").lower().split())
        for task, agent, patterns in self.ROUTES:
            if any(re.search(pattern, text) for pattern in patterns):
                return {
                    "task": task,
                    "agent": agent,
                    "requires_confirmation": task == "discover",
                    "execution": "advisory_only",
                }
        return {
            "task": "chat",
            "agent": "orchestrator",
            "requires_confirmation": False,
            "execution": "advisory_only",
        }


class AgentRouter:
    """Routes user questions to a specialist prompt and optional hosted Llama."""

    CONTEXT_KEYS = {"jobs", "resume_summary", "match_results", "profile_summary", "semantic_context"}

    def __init__(self):
        self.client = LlamaClient()
        self.planner = TaskPlanner()

    @classmethod
    def _safe_context(cls, context: dict | None) -> dict[str, Any]:
        """Only pass explicit, non-secret domain summaries to the hosted model."""
        if not isinstance(context, dict):
            return {}
        return {
            key: context[key]
            for key in cls.CONTEXT_KEYS
            if key in context
        }

    def run(self, message: str, context: dict | None = None) -> AgentResult:
        plan = self.planner.plan(message)
        safe_context = self._safe_context(context)
        guidance = {
            "discovery": (
                "Discovery specialist: help refine role, location, seniority, and "
                "source criteria. A chat request does not start a live search. After explicit user confirmation, "
                "the authenticated discovery endpoint delegates to Job Acquisition, "
                "which uses configured read-only MCP job-board tools. Never claim "
                "listings were fetched unless job records are provided."
            ),
            "resume": (
                "Resume specialist: discuss only the supplied resume summary. "
                "Do not claim to have opened or parsed a resume unless a summary "
                "is present in the supplied context."
            ),
            "matching": (
                "Matching specialist: explain the deterministic matching process. "
                "Never invent, estimate, or alter a numeric match score."
            ),
            "explanation": (
                "Explanation specialist: explain only supplied job and match evidence. "
                "Clearly state when evidence is missing."
            ),
            "orchestrator": (
                "Orchestrator: answer general A-JENT questions and explain which "
                "specialist handles each type of request."
            ),
        }
        system = (
            "You are A-JENT, a controlled job-discovery assistant. Llama 3.3 is "
            "the reasoning and language layer, not the source of truth for job data. "
            "Python services own fetching, parsing, normalization, TF-IDF/cosine "
            "scoring, filters, deduplication, persistence, and notifications. "
            "Use only supplied context as factual evidence. Never invent live jobs, "
            "resume contents, scores, or completed actions. A chat message must not "
            "submit applications, send notifications, or modify user data. "
            "Be concise and state uncertainty. " + guidance[plan["agent"]]
        )

        if self.client.configured:
            prompt = message
            if safe_context:
                prompt += "\n\nVerified application context (JSON): " + json.dumps(
                    safe_context, ensure_ascii=False, default=str
                )[:10000]
            try:
                answer = self.client.chat([
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ])
            except LLMError as exc:
                answer = (
                    "The request was routed to the " + plan["agent"]
                    + " agent, but the hosted Llama service is temporarily unavailable. "
                    "Please retry after checking the provider configuration."
                )
                llm_error = str(exc)
        else:
            answer = (
                "The request was routed to the "
                + plan["agent"]
                + " agent, but hosted Llama 3.3 is not configured. "
                "Set LLAMA_API_BASE_URL and LLAMA_API_KEY to enable AI responses."
            )

        result_data = {
            "plan": plan,
            "llm_configured": self.client.configured,
            "context_attached": sorted(safe_context.keys()),
        }
        if "llm_error" in locals():
            result_data["llm_error"] = llm_error

        return AgentResult(
            agent=plan["agent"],
            answer=answer,
            data=result_data,
        )


router = AgentRouter()
