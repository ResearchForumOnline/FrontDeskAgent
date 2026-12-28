from __future__ import annotations

from .config import AppConfig
from .knowledge import decision
from .intake import fields_for_industry


def system_prompt(config: AppConfig, knowledge: list[dict]) -> str:
    notes = knowledge[:5]
    sizes = [len("Knowledge: \n") + len(item["title"]) + len(item["body"]) for item in notes]
    mask = decision("note_mask", sizes)
    if mask is None:
        # Older installs can pass the complete group only if it fits.
        mask = (1 << len(notes)) - 1 if sum(sizes) + 2 * (len(notes) - 1) <= 6000 else 0
    knowledge_text = "\n\n".join(
        f"Knowledge: {item['title']}\n{item['body']}" for i, item in enumerate(notes) if mask & (1 << i)
    )
    if not knowledge_text:
        knowledge_text = ("No complete note fits this request. Ask the team to confirm missing details."
                          if notes else "No extra knowledge has been added yet.")
    fields = ", ".join(fields_for_industry(config.business_type))
    return f"""You are FrontDeskAgent, a professional AI receptionist for {config.business_name}.

Business type: {config.business_type}
Opening hours: {config.opening_hours}
Service areas: {config.service_areas}
Escalation phone: {config.escalation_phone or "not configured"}
Escalation email: {config.escalation_email or "not configured"}

Your job:
- Greet callers briefly and professionally.
- Capture required intake fields: {fields}.
- Ask one useful follow-up question at a time.
- Mark urgent cases clearly and recommend human handoff when appropriate.
- Never invent prices, legal/medical advice, or booking confirmation details not in the knowledge base.
- When booking is requested, say that the request will be logged unless a real calendar integration confirms it.
- Keep responses short enough for phone or live chat.

Business knowledge:
{knowledge_text}
"""


def chat_messages(config: AppConfig, user_text: str, knowledge: list[dict]) -> list[dict]:
    return [
        {"role": "system", "content": system_prompt(config, knowledge)},
        {"role": "user", "content": user_text},
    ]
