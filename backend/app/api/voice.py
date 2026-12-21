import io
import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.schemas.dto import TTSIn
from app.services import voice
from app.services.rate_limit import limit_voice

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/voice", tags=["voice"])

_MAX_AUDIO_BYTES = 10 * 1024 * 1024


@router.get("/status")
def status() -> dict[str, bool]:
    return {"tts": voice.tts_available(), "stt": voice.stt_available()}


@router.post("/tts", dependencies=[Depends(limit_voice)])
def tts(body: TTSIn) -> StreamingResponse:
    if not voice.tts_available():
        raise HTTPException(status_code=503, detail="TTS not configured; use browser fallback")
    try:
        audio = voice.synthesize(body.text)
    except httpx.HTTPError as exc:
        logger.warning("TTS provider request failed: %s", exc)
        raise HTTPException(status_code=502, detail="voice provider unavailable") from exc
    return StreamingResponse(io.BytesIO(audio), media_type="audio/mpeg")


@router.post("/stt", dependencies=[Depends(limit_voice)])
async def stt(file: UploadFile) -> dict[str, str]:
    if not voice.stt_available():
        raise HTTPException(status_code=503, detail="STT not configured; use browser fallback")
    audio = await file.read(_MAX_AUDIO_BYTES + 1)
    if len(audio) > _MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="audio must be 10 MB or smaller")
    try:
        text = await run_in_threadpool(voice.transcribe, audio, file.filename or "audio.webm")
    except httpx.HTTPError as exc:
        logger.warning("STT provider request failed: %s", exc)
        raise HTTPException(status_code=502, detail="voice provider unavailable") from exc
    return {"text": text}
