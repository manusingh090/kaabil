"""Endpoints: POST /speech/asr, POST /speech/tts"""
from fastapi import APIRouter, File, Query, Response, UploadFile

from app.core.deps import ProvidersDep, UserDep
from app.core.errors import AppError, unavailable
from app.schemas.core import AsrOut, Lang, TtsIn
from app.services import speech
from app.services.bhashini import BhashiniError

router = APIRouter(prefix="/speech", tags=["speech"])
MAX_AUDIO_BYTES = 20 * 1024 * 1024


@router.post("/asr", response_model=AsrOut)
def asr(user: UserDep, providers: ProvidersDep, file: UploadFile = File(...), lang: Lang = Query("hi")) -> AsrOut:
    audio = file.file.read(MAX_AUDIO_BYTES + 1)
    if len(audio) > MAX_AUDIO_BYTES:
        raise AppError(413, "too_large", "Audio is larger than 20 MB")
    try:
        text, provider = speech.transcribe(providers.asr, audio, file.filename or "audio.wav", lang)
    except speech.SpeechUnavailable as exc:
        raise unavailable(f"Speech recognition unavailable: {exc}") from exc
    return AsrOut(text=text, provider=provider)


@router.post("/tts", response_class=Response, responses={200: {"content": {"audio/wav": {}}}})
def tts(body: TtsIn, user: UserDep, providers: ProvidersDep) -> Response:
    try:
        audio = providers.bhashini.synthesize(body.text, body.lang)
    except BhashiniError as exc:
        raise unavailable(f"Text to speech unavailable: {exc}") from exc
    return Response(content=audio, media_type="audio/wav")
