import datetime
import logging
from typing import Any, Dict, List, Optional, TypedDict
from langgraph.graph import END, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.BE.db.connect import SessionLocal
from src.BE.db.models import Task, TaskEmbedding
from src.BE.db.vector_type import AdaptiveVector
from src.BE.utils.embedding_utils import (
    cosine_distance_py,
    generate_embedding,
    get_openai_client,
)

logger = logging.getLogger("chat_service")


class ChatState(TypedDict, total=False):
    """
    Stateless single-turn chat state.
    Strictly does not store or persist conversation history.
    """
    query: str
    user_id: str
    docs: List[Dict[str, Any]]
    llm_payload: List[Dict[str, str]]
    raw_response: str
    response: str
    metadata: Dict[str, Any]


# =====================================================================
# Node 1: retrieve_docs from vector database
# =====================================================================
def retrieve_docs_node(state: ChatState) -> Dict[str, Any]:
    """
    Node 1: Retrieves the most relevant task documents from the PGVector database.
    Embeds the user's query and performs vector similarity search,
    scoped strictly to the authenticated user's tasks.
    """
    query = state.get("query", "").strip()
    user_id = state.get("user_id", "")
    top_k = 6

    if not query or not user_id:
        return {"docs": []}

    db: Session = SessionLocal()
    docs: List[Dict[str, Any]] = []

    try:
        # 1. Generate query embedding
        query_vector = generate_embedding(query, model="text-embedding-3-small")

        # 2. Check if native PGVector distance operator is available
        has_native_vector = AdaptiveVector._has_extension is True

        if has_native_vector:
            # Native PGVector search using cosine distance operator (<=>)
            stmt = (
                select(TaskEmbedding, Task)
                .join(Task, TaskEmbedding.taskid == Task.id)
                .where(Task.user_id == user_id)
                .order_by(TaskEmbedding.embedding.cosine_distance(query_vector))
                .limit(top_k)
            )
            results = db.execute(stmt).all()

            for emb_rec, task in results:
                docs.append({
                    "task_id": task.id,
                    "title": task.title,
                    "description": task.description or "",
                    "task_date": str(task.task_date),
                    "start_time": task.start_time or "",
                    "end_time": task.end_time or "",
                    "priority": task.priority,
                    "status": task.status,
                    "location_or_tag": task.location_or_tag or "",
                    "content": emb_rec.content,
                })
        else:
            # Compatible / fallback mode: query user's task embeddings and rank by cosine distance in Python
            records = (
                db.query(TaskEmbedding, Task)
                .join(Task, TaskEmbedding.taskid == Task.id)
                .filter(Task.user_id == user_id)
                .all()
            )

            scored_tasks = []
            for emb_rec, task in records:
                dist = cosine_distance_py(emb_rec.embedding, query_vector)
                scored_tasks.append((dist, emb_rec, task))

            # Sort ascending by distance (closest first)
            scored_tasks.sort(key=lambda x: x[0])

            for dist, emb_rec, task in scored_tasks[:top_k]:
                docs.append({
                    "task_id": task.id,
                    "title": task.title,
                    "description": task.description or "",
                    "task_date": str(task.task_date),
                    "start_time": task.start_time or "",
                    "end_time": task.end_time or "",
                    "priority": task.priority,
                    "status": task.status,
                    "location_or_tag": task.location_or_tag or "",
                    "distance": round(dist, 4),
                    "content": emb_rec.content,
                })

        logger.info(f"[ChatNode 1: retrieve_docs] Retrieved {len(docs)} task docs for user {user_id}")

    except Exception as exc:
        logger.error(f"[ChatNode 1: retrieve_docs] Error querying vector database: {exc}")
    finally:
        db.close()

    return {"docs": docs}


# =====================================================================
# Node 2: Prepare the LLM payload
# =====================================================================
def prepare_payload_node(state: ChatState) -> Dict[str, Any]:
    """
    Node 2: Constructs the prompt and payload for the LLM.
    Strictly stateless: does NOT include past chat history.
    Provides context from the retrieved vector docs.
    """
    query = state.get("query", "").strip()
    docs = state.get("docs", [])
    today_str = datetime.date.today().strftime("%A, %d %B %Y")

    # Format retrieved task documents into structured context
    context_blocks = []
    for idx, d in enumerate(docs, 1):
        context_blocks.append(
            f"--- Task {idx} ---\n"
            f"Title: {d['title']}\n"
            f"Description: {d['description']}\n"
            f"Date: {d['task_date']}\n"
            f"Time: {d['start_time']} - {d['end_time']}\n"
            f"Priority: {d['priority']} | Status: {d['status']}\n"
            f"Tag/Location: {d['location_or_tag']}"
        )

    context_str = "\n\n".join(context_blocks) if context_blocks else "No matching tasks found in your task database."

    system_instruction = (
        "You are the intelligent DigitalSelf Task Assistant.\n"
        f"Today's Date: {today_str}.\n\n"
        "Instructions:\n"
        "1. Answer the user's question clearly, concisely, and accurately based on the Task Documents provided below.\n"
        "2. If the user asks about tasks for a specific date (e.g., 'what are tasks of date 23 November 2026', 'today', 'tomorrow'), check the Task Date field and present matching tasks with their title, time, priority, and status.\n"
        "3. If no tasks match the user's specific filter or date, clearly state that there are no scheduled tasks matching the criteria, and summarize any other close upcoming tasks if relevant.\n"
        "4. Format the output cleanly with markdown bullet points or bold titles for easy reading.\n"
        "5. Do NOT make up tasks that do not appear in the task documents."
    )

    user_content = (
        f"=== RELEVANT TASK DOCUMENTS ===\n"
        f"{context_str}\n\n"
        f"=== USER QUESTION ===\n"
        f"{query}"
    )

    llm_payload = [
        {"role": "system", "content": system_instruction},
        {"role": "user", "content": user_content},
    ]

    logger.info(f"[ChatNode 2: prepare_payload] Prepared payload with {len(docs)} docs context")
    return {"llm_payload": llm_payload}


# =====================================================================
# Node 3: LLM call
# =====================================================================
def llm_call_node(state: ChatState) -> Dict[str, Any]:
    """
    Node 3: Executes the LLM call using OpenAI's gpt-4o-mini model.
    """
    llm_payload = state.get("llm_payload", [])
    if not llm_payload:
        return {"raw_response": "I didn't receive an input message to process."}

    client = get_openai_client()
    try:
        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=llm_payload,
            temperature=0.2,
            max_tokens=800,
        )
        raw_reply = completion.choices[0].message.content or ""
        logger.info("[ChatNode 3: llm_call] Received LLM response successfully")
        return {"raw_response": raw_reply}
    except Exception as exc:
        logger.error(f"[ChatNode 3: llm_call] OpenAI LLM call failed: {exc}")
        return {
            "raw_response": f"I encountered an issue processing your request: {str(exc)}"
        }


# =====================================================================
# Node 4: Process LLM response & return
# =====================================================================
def process_response_node(state: ChatState) -> Dict[str, Any]:
    """
    Node 4: Formats and packages the final chatbot response.
    Attaches metadata (docs count, model, timestamp).
    """
    raw_response = state.get("raw_response", "").strip()
    docs = state.get("docs", [])

    final_response = raw_response or "I couldn't generate a response. Please try asking again."
    metadata = {
        "docs_retrieved": len(docs),
        "model_used": "gpt-4o-mini",
        "processed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }

    logger.info(f"[ChatNode 4: process_response] Final response ready ({len(final_response)} chars)")
    return {
        "response": final_response,
        "metadata": metadata,
    }


# =====================================================================
# LangGraph Workflow Construction
# =====================================================================
def create_chatbot_graph():
    """
    Builds the 4-node LangGraph pipeline:
    1. retrieve_docs (vector search)
    2. prepare_payload (context & prompt synthesis)
    3. llm_call (OpenAI gpt-4o-mini)
    4. process_response (response processing & formatting)
    """
    workflow = StateGraph(ChatState)

    # 4 Nodes
    workflow.add_node("retrieve_docs", retrieve_docs_node)
    workflow.add_node("prepare_payload", prepare_payload_node)
    workflow.add_node("llm_call", llm_call_node)
    workflow.add_node("process_response", process_response_node)

    # Linear Pipeline
    workflow.set_entry_point("retrieve_docs")
    workflow.add_edge("retrieve_docs", "prepare_payload")
    workflow.add_edge("prepare_payload", "llm_call")
    workflow.add_edge("llm_call", "process_response")
    workflow.add_edge("process_response", END)

    return workflow.compile()


# Singleton compiled graph
chatbot_graph = create_chatbot_graph()


def process_chat_query(user_id: str, query: str) -> Dict[str, Any]:
    """
    Public entry point to execute the LangGraph chatbot pipeline.
    Stateless: query & user_id in, structured response out.
    """
    initial_state: ChatState = {
        "query": query,
        "user_id": user_id,
        "docs": [],
        "llm_payload": [],
        "raw_response": "",
        "response": "",
        "metadata": {},
    }

    final_state = chatbot_graph.invoke(initial_state)

    return {
        "response": final_state.get("response", ""),
        "docs": final_state.get("docs", []),
        "metadata": final_state.get("metadata", {}),
    }
