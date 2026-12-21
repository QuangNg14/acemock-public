import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.base import Difficulty, QuantCategory, Round, Track

# Caps match the column sizes, and bound what each request can cost in LLM/voice usage.
CompanyName = Annotated[str, Field(min_length=1, max_length=120)]
LongText = Annotated[str, Field(max_length=5000)]


class QuestionOut(BaseModel):
    id: uuid.UUID
    company: str
    role_category: str | None
    track: Track
    round: Round
    difficulty: Difficulty | None
    title: str
    prompt: str
    topics: str | None
    leetcode_number: int | None
    # solution is intentionally omitted from the public shape (Pro-gated separately).
    model_config = ConfigDict(from_attributes=True)


class StartMockIn(BaseModel):
    company: CompanyName
    track: Track = Track.swe
    round: Round = Round.coding
    question_id: uuid.UUID | None = None


class TurnOut(BaseModel):
    position: int
    speaker: str
    content: str
    is_hint: bool
    model_config = ConfigDict(from_attributes=True)


class MockSessionOut(BaseModel):
    id: uuid.UUID
    company: str
    track: Track
    round: Round
    status: str
    hints_used: int
    question: QuestionOut | None = None
    turns: list[TurnOut] = []


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=8000)


class ScorecardOut(BaseModel):
    overall: float
    recommendation: str
    breakdown: list[dict]
    strengths: str | None
    improvements: str | None


class StoryIn(BaseModel):
    title: str = Field(max_length=200)
    situation: LongText
    task: LongText
    action: LongText
    result: LongText
    target_companies: list[Annotated[str, Field(max_length=120)]] = Field([], max_length=20)


class StoryOut(BaseModel):
    id: uuid.UUID
    title: str
    mapped_values: list[dict] = []
    target_companies: list[str] = []


class DrillIn(BaseModel):
    story_id: uuid.UUID
    company: str = Field(max_length=120)
    value_probed: str = Field(max_length=160)
    answer: str = Field(max_length=8000)


class DrillOut(BaseModel):
    score: float | None
    structure_score: float | None
    specificity_score: float | None
    feedback: str | None
    followups: list[str] = []


class QuantDrillOut(BaseModel):
    id: uuid.UUID
    category: QuantCategory
    difficulty: Difficulty
    firm_tracks: str | None
    prompt: str
    time_limit_seconds: int | None
    model_config = ConfigDict(from_attributes=True)


class QuantAttemptIn(BaseModel):
    drill_id: uuid.UUID
    response: LongText
    elapsed_seconds: float | None = Field(None, ge=0, le=86_400)


class QuantAttemptOut(BaseModel):
    correct: bool
    feedback: str | None
    reasoning_quality: float | None = None


class TTSIn(BaseModel):
    text: str = Field(min_length=1, max_length=2500)


class CheckoutIn(BaseModel):
    plan: Literal["pro", "quant"] = "pro"


class CheckoutOut(BaseModel):
    url: str


class BillingMeOut(BaseModel):
    authenticated: bool
    is_pro: bool
    email: str | None = None


class SolutionOut(BaseModel):
    solution: str | None = None
    answer: str | None = None
    solution_steps: str | None = None

