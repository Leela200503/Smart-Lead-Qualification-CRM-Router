# TRYAM Automations — Smart Lead Qualification & CRM Router

This project implements an end-to-end lead qualification workflow that accepts structured inbound JSON, evaluates lead quality using an LLM prompt, routes the result as a high-priority or nurture path, and logs or dispatches alerts using safe fallbacks.

## Features

- Webhook endpoint accepting `full_name`, `work_email`, `estimated_budget`, `company_size`, and `project_description`
- Strict JSON-only LLM evaluation prompt
- Fallback scoring and domain categorization when the LLM fails or returns malformed JSON
- High-priority route to Google Sheets + Slack alert
- Low-priority route to a nurture email draft
- Safe, non-failing handling for missing fields and integration errors

## Run locally

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

## Example payload

```json
{
  "full_name": "Aisha Khan",
  "work_email": "aisha@northstar.ai",
  "estimated_budget": 180000,
  "company_size": 180,
  "project_description": "We need an AI sales assistant to automate outreach and CRM routing for our B2B pipeline."
}
```

## Post to the webhook

```bash
curl -X POST http://localhost:8000/webhook/lead \
  -H "Content-Type: application/json" \
  -d '{
    "full_name": "Aisha Khan",
    "work_email": "aisha@northstar.ai",
    "estimated_budget": 180000,
    "company_size": 180,
    "project_description": "We need an AI sales assistant to automate outreach and CRM routing for our B2B pipeline."
  }'
```

## Environment variables

Copy `.env.example` to `.env` and fill in any optional integrations:

- `OPENAI_API_KEY`
- `OPENAI_MODEL`
- `WEBHOOK_SECRET`
- `GOOGLE_SHEETS_URL`
- `SLACK_WEBHOOK_URL`
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_TO`

## Prompt design

The LLM prompt is intentionally strict: it requires a JSON-only response with `lead_score`, `domain`, and `reasoning`. This reduces schema drift and makes fallback logic resilient if the model output is malformed.

## Error handling strategy

- Missing fields are normalized to safe defaults
- Malformed or empty LLM output triggers a heuristic fallback score
- HTTP timeouts are caught and downgraded to safe logs
- The app never crashes when a third-party integration fails; it logs and continues

## Submission notes

This workspace includes a portable workflow export in `workflow_export.json`, which can be adapted for import into n8n or used as a reference blueprint for custom code automation.
