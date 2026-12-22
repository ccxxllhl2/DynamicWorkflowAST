"""Local Agent Provider stand-in. Same contract as an external provider."""

from __future__ import annotations

from typing import Any


def invoke_local(provider_id: str, instruction: str, payload: dict[str, Any]) -> dict[str, Any]:
    text = str(payload.get("requirement") or payload.get("text") or payload.get("input") or "")
    if provider_id == "local.analyst":
        needs_review = "review" in text.lower() or "审批" in text or "合规" in text
        analysis = f"analyzed:{text[:200]}"
        return {
            "analysis": analysis,
            "summary": analysis,
            "needs_review": needs_review,
            "instruction": instruction,
        }
    if provider_id == "local.writer":
        story = f"As a user, I want {text[:160]}, so that the requirement is met."
        return {"document": story, "user_story": story, "text": story, "instruction": instruction}
    if provider_id == "local.reviewer":
        return {"approved": True, "notes": "local reviewer accepted the draft", "instruction": instruction}
    raise ValueError(f"unknown local provider: {provider_id}")


LOCAL_PROVIDERS = {
    "local.analyst": "Local analyst",
    "local.writer": "Local writer",
    "local.reviewer": "Local reviewer",
}
