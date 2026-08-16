import json
import os
from typing import Any, Dict

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from src.lead_router import LeadQualifyService, normalize_lead_payload, route_lead

app = FastAPI(title="TRYAM Lead Qualification Router")
service = LeadQualifyService()


@app.get("/")
def health() -> Dict[str, Any]:
    return {"status": "ok", "service": "TRYAM lead router"}


@app.get("/health")
def health_check() -> Dict[str, Any]:
    return {"status": "healthy"}


@app.post("/webhook/lead")
async def inbound_lead(request: Request) -> JSONResponse:
    try:
        payload = await request.json()
    except ValueError:
        return JSONResponse({"status": "error", "message": "Request body must be valid JSON."}, status_code=400)

    if not isinstance(payload, dict):
        return JSONResponse({"status": "error", "message": "JSON payload must be an object."}, status_code=400)

    try:
        lead = normalize_lead_payload(payload)
    except TypeError as exc:
        return JSONResponse({"status": "error", "message": str(exc)}, status_code=400)

    warnings: list[str] = []
    if not lead["work_email"] or lead["work_email"] == "unknown@example.com":
        warnings.append("Missing or invalid work_email; using placeholder.")
    if not lead["project_description"]:
        warnings.append("Missing project_description; qualification may be less accurate.")

    evaluation = service.evaluate_lead(lead)
    routing = route_lead(evaluation)

    try:
        _log_record(lead, evaluation, routing)
    except Exception:
        warnings.append("Record logging failed; workflow continued safely.")

    if routing["route"] == "sales_handoff":
        try:
            _send_internal_alert(lead, evaluation, routing)
        except Exception:
            warnings.append("Slack or alert delivery failed; alert fallback remained in app logs.")
    else:
        try:
            _send_follow_up_email(lead, evaluation, routing)
        except Exception:
            warnings.append("Follow-up email generation failed; nurture queue fallback remained in app logs.")

    return JSONResponse(
        {
            "status": "processed",
            "lead": lead,
            "evaluation": evaluation,
            "routing": routing,
            "warnings": warnings,
        },
        status_code=200,
    )


def _log_record(lead: Dict[str, Any], evaluation: Dict[str, Any], routing: Dict[str, Any]) -> None:
    sheet_url = os.getenv("GOOGLE_SHEETS_URL")
    if not sheet_url:
        print(json.dumps({"event": "lead_logged", "lead": lead, "evaluation": evaluation, "routing": routing}, ensure_ascii=False))
        return

    record = {
        "full_name": lead["full_name"],
        "work_email": lead["work_email"],
        "estimated_budget": lead["estimated_budget"],
        "company_size": lead["company_size"],
        "project_description": lead["project_description"],
        "lead_score": evaluation["lead_score"],
        "domain": evaluation["domain"],
        "route": routing["route"],
    }

    httpx.post(sheet_url, json=record, timeout=15.0)


def _send_internal_alert(lead: Dict[str, Any], evaluation: Dict[str, Any], routing: Dict[str, Any]) -> None:
    slack_url = os.getenv("SLACK_WEBHOOK_URL")
    if not slack_url:
        print(json.dumps({"event": "internal_alert", "lead": lead, "evaluation": evaluation, "routing": routing}, ensure_ascii=False))
        return

    payload = {
        "text": (
            f"High-priority lead: {lead['full_name']} ({lead['work_email']})\n"
            f"Score: {evaluation['lead_score']}/10 | Domain: {evaluation['domain']}\n"
            f"Budget: ${lead['estimated_budget']:,} | Company size: {lead['company_size']}"
        )
    }
    httpx.post(slack_url, json=payload, timeout=15.0)


def _send_follow_up_email(lead: Dict[str, Any], evaluation: Dict[str, Any], routing: Dict[str, Any]) -> None:
    email_to = os.getenv("SMTP_TO", lead["work_email"])
    email_body = (
        f"Hi {lead['full_name']},\n\n"
        "Thank you for reaching out to TRYAM Automations. We have received your inquiry and would love to learn more about your goals. "
        "Our team will review the information and follow up with a tailored recommendation when the timing is right.\n\n"
        f"In the meantime, feel free to share more specifics about your project and budget.\n\n"
        "Best regards,\nTRYAM Automations"
    )

    print(json.dumps({
        "event": "follow_up_email_drafted",
        "to": email_to,
        "subject": "Thanks for your interest in TRYAM Automations",
        "body": email_body,
        "lead_score": evaluation["lead_score"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
