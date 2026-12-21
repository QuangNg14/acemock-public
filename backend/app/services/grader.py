"""Grader service: rubric-calibrated scoring of a finished session."""

import json
import logging
import math
from typing import Any

from app.ai.prompts.grader import grader_system_prompt, grader_user_prompt
from app.models.mock_session import MockTurn
from app.models.rubric import Rubric
from app.services import llm

logger = logging.getLogger(__name__)

_RECOMMENDATIONS = {"strong_no", "no", "lean_no", "lean_yes", "yes"}


def _criteria_payload(rubric: Rubric) -> list[dict[str, Any]]:
    return [
        {
            "name": c.name,
            "description": c.description,
            "weight": c.weight,
            "anchor_1": c.anchor_1,
            "anchor_3": c.anchor_3,
            "anchor_5": c.anchor_5,
        }
        for c in rubric.criteria
    ]


def grade(rubric: Rubric, transcript: list[MockTurn], hints_used: int) -> dict[str, Any]:
    criteria = _criteria_payload(rubric)
    convo = [{"speaker": t.speaker.value, "content": t.content} for t in transcript]
    result = llm.complete_json(
        system=grader_system_prompt(),
        user=grader_user_prompt(criteria, convo, hints_used),
        max_tokens=1100,
    )
    return _normalize(result, criteria)


def _normalize(result: dict[str, Any], criteria: list[dict[str, Any]]) -> dict[str, Any]:
    """Recompute the overall from the rubric's own criteria and weights.

    The transcript can influence the model's output, so only scores for real criteria
    count, once each and within 1 to 5. Raises ValueError when none can be used.
    """
    by_name = {_key(c["name"]): c for c in criteria}
    breakdown: list[dict[str, Any]] = []
    for item in result.get("breakdown") or []:
        criterion = by_name.pop(_key(item.get("criterion")), None) if _is_scored(item) else None
        if criterion is None:
            continue
        breakdown.append(
            {
                "criterion": criterion["name"],
                "score": min(5.0, max(1.0, float(item["score"]))),
                "weight": criterion["weight"],
                "justification": str(item.get("justification") or ""),
            }
        )
    if not breakdown:
        raise ValueError("model output scored none of the rubric criteria")
    if by_name:
        logger.warning("Grader left out rubric criteria: %s", sorted(by_name))

    total_w = sum(b["weight"] for b in breakdown) or 1.0
    result["overall"] = round(sum(b["score"] * b["weight"] for b in breakdown) / total_w, 2)
    rec = result.get("recommendation", "lean_no")
    if rec not in _RECOMMENDATIONS:
        result["recommendation"] = _bucket(result.get("overall", 0.0))
    result["breakdown"] = json.dumps(breakdown)
    return result


def _key(name: Any) -> str:
    return str(name or "").strip().casefold()


def _is_scored(item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    try:
        return math.isfinite(float(item.get("score")))
    except (TypeError, ValueError):
        return False


def _bucket(overall: float) -> str:
    if overall >= 4.3:
        return "yes"
    if overall >= 3.5:
        return "lean_yes"
    if overall >= 2.8:
        return "lean_no"
    if overall >= 2.0:
        return "no"
    return "strong_no"
