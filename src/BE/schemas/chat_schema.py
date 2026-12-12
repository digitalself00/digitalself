from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000, description="User's query to the chatbot")


class ChatResponse(BaseModel):
    response: str = Field(..., description="LLM generated answer based on retrieved vector tasks")
    docs: List[Dict[str, Any]] = Field(default_factory=list, description="Retrieved vector task documents")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Execution metadata")


class TranscribeResponse(BaseModel):
    text: str = Field(..., description="Transcribed text from audio input")


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4096, description="Text to synthesize into speech")
    voice: Literal["alloy", "echo", "fable", "onyx", "nova", "shimmer"] = Field(
        default="nova",
        description="OpenAI TTS voice preset",
    )
