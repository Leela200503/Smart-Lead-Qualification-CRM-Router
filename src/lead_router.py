import json
import os
import re
from typing import Any, Dict, Optional

import httpx


class LeadQualifyService:
    def __init__(self, model: Optional[str] = None):
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.api_key = os.getenv("OPENAI_API_KEY")
        self.base_url = "https://api.openai.com/v1/chat/completions"

    @staticmethod
    def normalize(payload: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        normalized = payload or {}
        if not isinstance(normalized, dict):
            raise TypeError("Lead payload must be a JSON object.")

        full_name = str(normalized.get("full_name") or normalized.get("name") or "Unknown Lead").strip()
        work_email = str(normalized.get("work_email") or normalized.get("email") or "unknown@example.com").strip()
        if "@" not in work_email:
            work_email = "unknown@example.com"

        estimated_budget = normalized.get("estimated_budget") or normalized.get("budget") or 0
        estimated_budget = LeadQualifyService._coerce_int(estimated_budget)

        company_size = normalized.get("company_size") or normalized.get("team_size") or 0
        company_size = LeadQualifyService._coerce_int(company_size)

        project_description = normalized.get("project_description") or normalized.get("description") or ""
        project_description = str(project_description).strip()

        return {
            "full_name": full_name,
            "work_email": work_email,
            "estimated_budget": estimated_budget,
            "company_size": company_size,
            "project_description": project_description,
        }

    @staticmethod
    def _coerce_int(value: Any) -> int:
        if value is None or value == "":
            return 0
        if isinstance(value, (int, float)):
            return int(value)
        if isinstance(value, str):
            cleaned = re.sub(r"[^0-9.-]", "", value)
            if cleaned in {"", "-", "."}:
                return 0
            try:
                return int(float(cleaned))
            except ValueError:
                return 0
        return 0

    def build_prompt(self, lead: Dict[str, Any]) -> str:
        return f"""
You are a sales qualification assistant for TRYAM Automations.
Review the incoming lead and determine if it is likely to convert into a paid solution.

Return ONLY valid JSON with this schema:
{{
  "lead_score": 1-10,
  "domain": "short industry category",
  "reasoning": "brief explanation"
}}

Lead details:
- Full Name: {lead.get('full_name', 'Unknown Lead')}
- Work Email: {lead.get('work_email', 'unknown@example.com')}
- Estimated Budget: ${lead.get('estimated_budget', 0):,}
- Company Size: {lead.get('company_size', 0)} employees
- Project Description: {lead.get('project_description', '')}

Scoring guidance:
- High budget, large company size, and a clear problem statement usually increase score.
- Low budget, small company size, and vague descriptions usually reduce score.
- Use domain labels like: AI Automation, SaaS, E-commerce, Manufacturing, Healthcare, Education, Legal, Real Estate, Finance, or General Business.
- Keep the responses strict and JSON-only.
""".strip()

    def call_llm(self, prompt: str) -> str:
        if not self.api_key:
            return ""

        try:
            resp = httpx.post(
                self.base_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": "You produce valid JSON only."},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.2,
                },
                timeout=20.0,
            )
            resp.raise_for_status()
            payload = resp.json()
            return payload["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, ValueError):
            return ""

    @staticmethod
    def _extract_json_snippet(text: str) -> Optional[Dict[str, Any]]:
        if not text:
            return None
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\s*```\s*$", "", cleaned, flags=re.IGNORECASE)
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if match:
            candidate = match.group(0)
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                pass
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            return None

    @staticmethod
    def _fallback_evaluation(lead: Dict[str, Any]) -> Dict[str, Any]:
        score = 3
        budget = lead.get("estimated_budget", 0) or 0
        company_size = lead.get("company_size", 0) or 0
        description = (lead.get("project_description") or "").lower()

        if budget >= 50000:
            score += 3
        elif budget >= 15000:
            score += 2
        elif budget >= 5000:
            score += 1

        if company_size >= 50:
            score += 3
        elif company_size >= 10:
            score += 2
        elif company_size >= 3:
            score += 1

        if any(keyword in description for keyword in ["ai", "automation", "crm", "sales", "workflow", "pipeline", "lead", "chatbot"]):
            score += 2
        if any(keyword in description for keyword in ["need", "help", "want", "looking"]) and len(description) > 50:
            score += 1

        score = max(1, min(10, score))
        domains = [
            "AI Automation",
            "SaaS",
            "E-commerce",
            "Healthcare",
            "General Business",
        ]
        domain = "General Business"
        if "ai" in description or "automation" in description:
            domain = "AI Automation"
        elif "saas" in description or "software" in description:
            domain = "SaaS"

        return {
            "lead_score": score,
            "domain": domain,
            "reasoning": "Fallback heuristic applied because the LLM response was unavailable or malformed.",
        }

    def evaluate_lead(self, lead: Dict[str, Any], llm_response: Optional[str] = None) -> Dict[str, Any]:
        normalized = self.normalize(lead)

        if llm_response is not None:
            parsed = self._extract_json_snippet(llm_response)
            if parsed:
                score = self._coerce_int(parsed.get("lead_score", 0))
                domain = str(parsed.get("domain") or "General Business").strip() or "General Business"
                return {
                    "lead_score": max(1, min(10, score)),
                    "domain": domain,
                    "reasoning": str(parsed.get("reasoning") or "LLM-defined lead analysis."),
                }

        response = llm_response if llm_response is not None else self.call_llm(self.build_prompt(normalized))
        parsed = self._extract_json_snippet(response)
        if parsed:
            score = self._coerce_int(parsed.get("lead_score", 0))
            domain = str(parsed.get("domain") or "General Business").strip() or "General Business"
            return {
                "lead_score": max(1, min(10, score)),
                "domain": domain,
                "reasoning": str(parsed.get("reasoning") or "LLM-defined lead analysis."),
            }

        return self._fallback_evaluation(normalized)


def normalize_lead_payload(payload: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    return LeadQualifyService.normalize(payload)


def route_lead(result: Dict[str, Any]) -> Dict[str, Any]:
    score = int(result.get("lead_score", 0) or 0)
    domain = str(result.get("domain") or "General Business").strip() or "General Business"

    if score >= 7:
        return {
            "lead_score": score,
            "domain": domain,
            "priority": "high",
            "route": "sales_handoff",
            "actions": ["internal_alert", "log_to_sheet", "slack_notification"],
        }

    return {
        "lead_score": score,
        "domain": domain,
        "priority": "low",
        "route": "nurture",
        "actions": ["follow_up_email", "add_to_nurture_queue"],
    }
