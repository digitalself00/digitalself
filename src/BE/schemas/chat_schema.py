from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000, description="User's query to the chatbot")


class ChatResponse(BaseModel):
    response: str = Field(..., description="LLM generated answer based on retrieved vector tasks")
    docs: List[Dict[str, Any]] = Field(default_factory=list, description="Retrieved vector task documents")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Execution metadata")
