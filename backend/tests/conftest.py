import asyncio
import os
import time
import uuid
from collections.abc import AsyncGenerator, Callable, Iterator

os.environ["DATABASE_URL"] = "sqlite+aiosqlite://"
os.environ["ENVIRONMENT"] = "production"

import jwt  # noqa: E402
import pytest  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from app.models.base import Difficulty, QuantCategory, Round, Track  # noqa: E402
from app.models.quant import QuantDrill  # noqa: E402
from app.models.question import Question  # noqa: E402
from app.models.rubric import Rubric, RubricCriterion  # noqa: E402
from app.services import auth, rate_limit  # noqa: E402

ISSUER = "https://clerk.test"
ORIGIN = "https://app.test"
DRILL_ID = uuid.uuid4()
_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class _FakeJwks:
    def get_signing_key_from_jwt(self, _token: str) -> object:
        return type("SigningKey", (), {"key": _KEY.public_key()})


@pytest.fixture(autouse=True)
def configured(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    for name, value in {
        "environment": "production",
        "clerk_issuer": ISSUER,
        "clerk_jwks_url": f"{ISSUER}/jwks",
        "frontend_origin": ORIGIN,
        "llm_api_key": "",
        "anthropic_api_key": "",
        "stripe_secret_key": "",
        "stripe_webhook_secret": "",
    }.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(auth, "_get_jwks_client", lambda: _FakeJwks())
    rate_limit.reset()


@pytest.fixture
def sessions() -> Iterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def seed() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with maker() as db:
            db.add(
                Question(
                    company="BigTechCo",
                    track=Track.swe,
                    round=Round.coding,
                    title="Two Sum",
                    prompt="Find two numbers.",
                )
            )
            db.add(
                Rubric(
                    name="Coding",
                    track=Track.swe,
                    round=Round.coding,
                    criteria=[
                        RubricCriterion(name="Coding", description="d", weight=3.0),
                        RubricCriterion(name="Communication", description="d", weight=1.0),
                    ],
                )
            )
            db.add(
                QuantDrill(
                    id=DRILL_ID,
                    category=QuantCategory.brainteaser,
                    difficulty=Difficulty.easy,
                    prompt="Which shape?",
                    answer="Triangle",
                )
            )
            await db.commit()

    asyncio.run(seed())
    yield maker
    asyncio.run(engine.dispose())


@pytest.fixture
def client(sessions: async_sessionmaker[AsyncSession]) -> Iterator[TestClient]:
    async def override() -> AsyncGenerator[AsyncSession, None]:
        async with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def login() -> Callable[..., dict[str, str]]:
    def headers(sub: str = "alice", **claims: object) -> dict[str, str]:
        payload = {"sub": sub, "iss": ISSUER, "azp": ORIGIN, "exp": time.time() + 60, **claims}
        return {"Authorization": f"Bearer {jwt.encode(payload, _KEY, algorithm='RS256')}"}

    return headers
