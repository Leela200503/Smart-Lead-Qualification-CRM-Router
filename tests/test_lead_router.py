import json

import pytest

from src.lead_router import LeadQualifyService, normalize_lead_payload, route_lead


@pytest.fixture
def valid_payload():
    return {
        "full_name": "Aisha Khan",
        "work_email": "aisha@northstar.ai",
        "estimated_budget": 180000,
        "company_size": 180,
        "project_description": "We need an AI sales assistant to automate outbound outreach and CRM routing for our B2B pipeline."
    }


def test_normalize_lead_payload(valid_payload):
    normalized = normalize_lead_payload(valid_payload)

    assert normalized["full_name"] == "Aisha Khan"
    assert normalized["work_email"] == "aisha@northstar.ai"
    assert normalized["estimated_budget"] == 180000
    assert normalized["company_size"] == 180
    assert normalized["project_description"].startswith("We need an AI sales assistant")


def test_route_lead_high_priority(valid_payload):
    result = route_lead({
        "lead_score": 9,
        "domain": "AI Automation",
        "lead": normalize_lead_payload(valid_payload),
    })

    assert result["priority"] == "high"
    assert result["route"] == "sales_handoff"
    assert "internal_alert" in result["actions"]


def test_route_lead_low_priority(valid_payload):
    result = route_lead({
        "lead_score": 4,
        "domain": "General Business",
        "lead": normalize_lead_payload(valid_payload),
    })

    assert result["priority"] == "low"
    assert result["route"] == "nurture"
    assert "follow_up_email" in result["actions"]


def test_service_handles_missing_fields():
    service = LeadQualifyService()
    partial = {"full_name": "John Doe", "project_description": "Need a workflow"}

    normalized = service.normalize(partial)

    assert normalized["work_email"] == "unknown@example.com"
    assert normalized["estimated_budget"] == 0
    assert normalized["company_size"] == 0


def test_service_fallback_score_and_domain():
    service = LeadQualifyService()
    lead = normalize_lead_payload({
        "full_name": "Priya Nair",
        "work_email": "priya@demo.com",
        "estimated_budget": 12000,
        "company_size": 12,
        "project_description": "We are a SaaS startup and need help with AI marketing automation."
    })

    result = service.evaluate_lead(lead, llm_response=None)

    assert 1 <= result["lead_score"] <= 10
    assert result["domain"] in {"AI Automation", "SaaS", "General Business"}
    assert "lead_score" in result
