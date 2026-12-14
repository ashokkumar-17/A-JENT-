"""Regression tests for the automated-application source policy."""

from job_search_agent import AUTO_APPLY_PLATFORMS
from scrapers.auto_apply import PLATFORM_APPLY_FN


def test_indeed_is_not_a_supported_auto_apply_platform():
    assert "indeed" not in PLATFORM_APPLY_FN
    assert "indeed" not in [platform.lower() for platform in AUTO_APPLY_PLATFORMS]


def test_supported_auto_apply_platforms_are_explicit():
    assert set(PLATFORM_APPLY_FN) == {"internshala", "unstop"}
