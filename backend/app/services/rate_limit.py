"""Per-user rate limits for endpoints that call paid AI providers.

Counters live in process memory, which is exact for the single uvicorn worker in the
Dockerfile. Running more workers or replicas multiplies the limits.
"""

from collections.abc import Callable

from fastapi import Depends, HTTPException
from limits import RateLimitItem, parse_many
from limits.storage import MemoryStorage
from limits.strategies import FixedWindowRateLimiter

from app.models.user import User
from app.services.auth import require_user

_limiter = FixedWindowRateLimiter(MemoryStorage())


def _limit(bucket: str, rule: str) -> Callable[[User], None]:
    items: list[RateLimitItem] = parse_many(rule)

    def dependency(user: User = Depends(require_user)) -> None:
        for item in items:
            if not _limiter.hit(item, bucket, str(user.id)):
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please wait and try again.",
                    headers={"Retry-After": str(item.get_expiry())},
                )

    return dependency


limit_llm = _limit("llm", "20/minute;300/day")
limit_voice = _limit("voice", "20/minute;300/day")


def reset() -> None:
    """Clear all counters (used by tests)."""
    _limiter.storage.reset()
