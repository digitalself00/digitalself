from typing import Optional
from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from src.BE.db.models import User
from src.BE.schemas.chat_schema import (
    ChatRequest,
    ChatResponse,
    TTSRequest,
    TranscribeResponse,
)
from src.BE.service.ai_service import AIService
from src.BE.service.auth_service import get_current_user
from src.BE.service.chat_service import process_chat_query

router = APIRouter(prefix="/api/ai", tags=["AI Services"])


@router.post("/chat", response_model=ChatResponse, status_code=status.HTTP_200_OK)
async def chat_with_assistant(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Stateless 4-node LangGraph chatbot endpoint:
    1. retrieve_docs (Vector search in PGVector database)
    2. prepare_payload (Synthesize task context + system prompt)
    3. llm_call (OpenAI gpt-4o-mini completion)
    4. process_response (Format answer & attach metadata)

    No chat history stored or passed to LLM.
    """
    result = process_chat_query(user_id=current_user.id, query=request.message)
    return ChatResponse(
        response=result["response"],
        docs=result.get("docs", []),
        metadata=result.get("metadata", {}),
    )


@router.post("/speech-to-task", status_code=status.HTTP_200_OK)
async def speech_to_task(
    file: UploadFile = File(...),
    api_key: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
):
    """
    Accepts recorded voice audio (mp3/wav/webm/m4a), forwards to the
    speech-to-task service using OPENAI_API_KEY from .env, and returns
    structured task fields.
    """
    file_bytes = await file.read()
    filename = file.filename or "audio.mp3"
    content_type = file.content_type or "audio/mpeg"

    result = await AIService.process_speech_to_task(
        file_bytes=file_bytes,
        filename=filename,
        content_type=content_type,
        override_api_key=api_key,
    )
    return result


@router.post("/transcribe", response_model=TranscribeResponse, status_code=status.HTTP_200_OK)
async def transcribe_audio(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """
    Speech-to-Text: Accepts voice audio (webm/mp3/wav/m4a) from the chatbot mic
    and returns transcribed text using OpenAI Whisper.
    """
    file_bytes = await file.read()
    filename = file.filename or "audio.webm"
    text = await AIService.transcribe_audio(file_bytes=file_bytes, filename=filename)
    return TranscribeResponse(text=text)


@router.post("/text-to-speech", status_code=status.HTTP_200_OK)
async def text_to_speech(
    request: TTSRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Text-to-Speech: Converts chatbot response text into an MP3 audio stream
    using OpenAI TTS.
    """
    return await AIService.generate_text_to_speech(text=request.text, voice=request.voice)
