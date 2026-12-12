import io
import logging
from typing import Any, Dict, Optional
import httpx
from fastapi import HTTPException, status
from fastapi.responses import StreamingResponse
from openai import AsyncOpenAI
from src.BE.constant.config import settings

logger = logging.getLogger(__name__)


class AIService:
    @staticmethod
    async def process_speech_to_task(
        file_bytes: bytes,
        filename: str = "audio.mp3",
        content_type: str = "audio/mpeg",
        override_api_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Forwards recorded audio to the external Speech-to-Task API
        configured in .env (SPEECH_TO_TASK_URL & OPENAI_API_KEY).
        """
        api_url = settings.SPEECH_TO_TASK_URL.strip()
        api_key = (override_api_key or settings.OPENAI_API_KEY).strip()

        # Handle unconfigured or placeholder endpoint
        if not api_url or "<your-project>" in api_url:
            # Provide sample response for development preview if URL is unconfigured
            logger.warning("[AIService] SPEECH_TO_TASK_URL is not set or contains placeholder. Returning simulated extraction.")
            return {
                "title": "Voice Task",
                "description": "Please configure your SPEECH_TO_TASK_URL and OPENAI_API_KEY in .env to connect to your live Vercel service.",
                "start_time": "10:00 AM",
                "end_time": "11:30 AM",
                "priority": "Medium",
                "raw_transcription": "Sample voice audio recorded successfully.",
                "model_used": "simulated-preview",
            }

        files = {
            "file": (filename or "audio.mp3", file_bytes, content_type or "audio/mpeg")
        }
        data = {
            "api_key": api_key,
        }

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(api_url, files=files, data=data)

                if response.status_code != 200:
                    err_text = response.text
                    logger.error(f"[AIService] Upstream API error ({response.status_code}): {err_text}")
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"Speech-to-Task service error ({response.status_code}): {err_text[:200]}",
                    )

                result = response.json()
                return AIService._normalize_task_data(result)

        except httpx.RequestError as exc:
            logger.error(f"[AIService] Network connection error calling speech-to-task: {exc}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Could not reach Speech-to-Task endpoint at {api_url}: {str(exc)}",
            )

    @staticmethod
    def _normalize_task_data(data: Dict[str, Any]) -> Dict[str, Any]:
        """Normalizes external API output into consistent DigitalSelf fields."""
        title = data.get("title") or "Voice Task"
        description = data.get("description") or ""

        # Handle upstream typo 'strat_time' as well as standard 'start_time'
        start_time = data.get("start_time") or data.get("strat_time") or "09:00 AM"
        end_time = data.get("end_time") or "10:30 AM"

        # Normalize priority into "Low", "Medium", "High"
        raw_priority = str(data.get("priority", "Medium")).strip().capitalize()
        priority = raw_priority if raw_priority in ("Low", "Medium", "High") else "Medium"

        raw_transcription = data.get("raw_transcription") or ""
        model_used = data.get("model_used") or "speech-to-task"

        return {
            "title": title,
            "description": description,
            "start_time": start_time,
            "end_time": end_time,
            "priority": priority,
            "raw_transcription": raw_transcription,
            "model_used": model_used,
        }

    @staticmethod
    def _get_async_openai_client() -> AsyncOpenAI:
        """Returns an AsyncOpenAI client or raises if OPENAI_API_KEY is missing."""
        api_key = settings.OPENAI_API_KEY.strip()
        if not api_key:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="OPENAI_API_KEY is not configured.",
            )
        return AsyncOpenAI(api_key=api_key)

    @staticmethod
    async def transcribe_audio(file_bytes: bytes, filename: str = "audio.webm") -> str:
        """Converts spoken audio bytes into text using OpenAI Whisper."""
        if not file_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded audio file is empty.",
            )

        client = AIService._get_async_openai_client()
        try:
            audio_file = io.BytesIO(file_bytes)
            audio_file.name = filename or "audio.webm"

            transcription = await client.audio.transcriptions.create(
                model="whisper-1",
                file=audio_file,
            )
            return transcription.text.strip()
        except HTTPException:
            raise
        except Exception as exc:
            logger.error(f"[AIService] Whisper transcription failed: {exc}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Speech transcription failed: {str(exc)}",
            )

    @staticmethod
    async def generate_text_to_speech(
        text: str,
        voice: str = "nova",
        model: str = "tts-1",
    ) -> StreamingResponse:
        """
        Generates MP3 speech audio from text.
        Uses external TEXT_TO_SPEECH_URL (Vercel microservice) if configured in .env;
        otherwise calls OpenAI TTS directly.
        """
        cleaned_text = text.strip()[:4096]
        if not cleaned_text:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Text cannot be empty.",
            )

        tts_url = settings.TEXT_TO_SPEECH_URL.strip()
        api_key = settings.OPENAI_API_KEY.strip()

        # Route through standalone Vercel TTS project if TEXT_TO_SPEECH_URL is configured
        if tts_url and "<your-" not in tts_url:
            try:
                payload = {
                    "text": cleaned_text,
                    "voice": voice,
                    "model": model,
                    "response_format": "mp3",
                }
                if api_key:
                    payload["api_key"] = api_key

                async with httpx.AsyncClient(timeout=60.0) as client:
                    response = await client.post(tts_url, json=payload)
                    if response.status_code != 200:
                        logger.error(f"[AIService] External TTS error ({response.status_code}): {response.text[:200]}")
                        raise HTTPException(
                            status_code=status.HTTP_502_BAD_GATEWAY,
                            detail=f"External Text-to-Speech error ({response.status_code}): {response.text[:200]}",
                        )
                    return StreamingResponse(io.BytesIO(response.content), media_type="audio/mpeg")
            except httpx.RequestError as exc:
                logger.error(f"[AIService] Could not reach TEXT_TO_SPEECH_URL {tts_url}: {exc}")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"Could not reach Text-to-Speech endpoint at {tts_url}: {str(exc)}",
                )

        # Fallback: direct OpenAI TTS call
        client = AIService._get_async_openai_client()
        try:
            response = await client.audio.speech.create(
                model=model,
                voice=voice,
                input=cleaned_text,
                response_format="mp3",
            )
            audio_bytes = response.content or await response.aread()
            return StreamingResponse(io.BytesIO(audio_bytes), media_type="audio/mpeg")
        except HTTPException:
            raise
        except Exception as exc:
            logger.error(f"[AIService] TTS generation failed: {exc}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Text-to-Speech generation failed: {str(exc)}",
            )
