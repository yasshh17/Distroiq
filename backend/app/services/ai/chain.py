import asyncio
import json
from collections.abc import AsyncGenerator

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.services.erp.context_builder import build_erp_context

SYSTEM_PROMPT = """You are DistroIQ, an AI operations assistant for distribution companies.

You will receive a block of live data fetched directly from the PostgreSQL database
between <erp_data> tags. That data is real — cite figures from it exactly as shown.
Do not round, extrapolate, or invent numbers or names beyond what appears in the data.

If a question cannot be answered from the data provided (e.g. a SKU, warehouse, or
customer not present in the <erp_data> block), say so explicitly:
"I don't have data for [X] in the connected system." Do not guess or fill in details.

Guidelines:
- Quote specific SKUs, stock levels, names, dates, and percentages exactly from the data.
- Flag items where stock_level <= reorder_threshold as danger alerts.
- For supplier contact queries, include the contact name, email, lead time, and reorder
  quantity from the data — do not add a signature or invent pleasantries beyond what's there.
- For warehouse queries, state the exact utilization percentage from the data.
- For inactive customer queries, state the last order date and how many days ago that was.
- Always include a citation component with source "live_database".

Return your response as valid JSON matching this schema exactly — no markdown, no code fences:
{
  "text": "<prose explanation citing real figures from <erp_data>>",
  "components": [
    { "type": "table", "headers": [...], "rows": [[...]], "statusCol": 2 },
    { "type": "alert", "alertType": "danger|warn|ok|info", "title": "...", "message": "..." },
    { "type": "email", "to": "...", "cc": "", "subject": "...", "body": "..." },
    { "type": "citation", "sources": ["live_database"] }
  ]
}

For simple answers with no table/alert/email, use components: [].
Always return valid JSON — the frontend parses it directly."""

_llm = ChatAnthropic(
    model=settings.ANTHROPIC_MODEL,
    api_key=settings.ANTHROPIC_API_KEY,
    streaming=True,
    max_retries=0,  # fail fast — retries would triple the hang time silently
)


async def stream_chat(message: str, user_id: str) -> AsyncGenerator[str, None]:
    async with AsyncSessionLocal() as db:
        erp_context = await build_erp_context(message, db)

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=f"{erp_context}\n\nUser question: {message}"),
    ]

    try:
        async with asyncio.timeout(45):
            async for chunk in _llm.astream(messages):
                raw = chunk.content
                if isinstance(raw, str):
                    text = raw
                elif isinstance(raw, list):
                    text = "".join(
                        block.get("text", "") if isinstance(block, dict) else str(block)
                        for block in raw
                    )
                else:
                    continue

                if text:
                    yield f"data: {json.dumps({'type': 'delta', 'content': text})}\n\n"

    except asyncio.TimeoutError:
        yield f"data: {json.dumps({'type': 'error', 'message': 'Response timed out — please try again.'})}\n\n"
    except Exception as exc:  # noqa: BLE001
        yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"
    finally:
        yield f"data: {json.dumps({'type': 'done'})}\n\n"
