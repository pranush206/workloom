import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_principal
from app.core.permissions import Principal
from app.core.rate_limit import limiter
from app.db import get_db
from app.models.conversation import Citation, Conversation, Message, MessageRole
from app.models.enums import AgentRunStatus
from app.schemas.conversation import AskRequest, ConversationDetailOut, ConversationOut
from app.services.agent_runs import finish_run, log_tool_call, start_run
from app.services.ai.base import ProviderError
from app.services.ai.factory import get_chat_provider, get_embedding_provider
from app.services.project_agent import gather_project_context, looks_like_project_question
from app.services.retrieval import retrieve

router = APIRouter(prefix="/api", tags=["ask"])

KNOWLEDGE_SYSTEM_PROMPT = """You are WorkLoom's company knowledge assistant. Answer ONLY using the numbered \
passages given below, which come from the company's own documents. Every factual claim must be \
followed by its passage number in brackets, e.g. [1]. If the passages don't fully answer the \
question, say plainly what is missing instead of guessing. If passages disagree, say so explicitly. \
Never invent a policy, number, or fact that isn't in the passages. Be concise."""

PROJECT_SYSTEM_PROMPT = """You are WorkLoom's project status assistant. Answer ONLY using the project \
and task records given below, which are real database records, not estimates. Never infer an \
individual's performance or work quality from counts — only report status, blockers, and due dates \
as recorded. If the records don't answer the question, say so plainly. Be concise and factual."""


def _build_knowledge_prompt(question: str, chunks) -> str:
    parts = [f"Question: {question}", "", "Passages:"]
    for i, chunk in enumerate(chunks, start=1):
        heading = f" ({chunk.heading_path})" if chunk.heading_path else ""
        parts.append(f"[{i}] {chunk.document_title}{heading}:\n{chunk.content}")
    return "\n\n".join(parts)


def _build_project_prompt(question: str, context: str) -> str:
    return f"Question: {question}\n\nRecords:\n{context}"


def _knowledge_evidence_note(chunks) -> str:
    if not chunks:
        return "No matching evidence found in indexed documents."
    doc_count = len({c.document_id for c in chunks})
    plural_p = "s" if len(chunks) != 1 else ""
    plural_d = "s" if doc_count != 1 else ""
    return f"Supported by {len(chunks)} passage{plural_p} from {doc_count} document{plural_d}."


@router.post("/ask")
@limiter.limit("30/minute")
async def ask(
    request: Request,
    payload: AskRequest,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
):
    if payload.conversation_id:
        conversation = await db.get(Conversation, payload.conversation_id)
        if not conversation or conversation.user_id != principal.user.id:
            raise HTTPException(404, "Conversation not found.")
    else:
        conversation = Conversation(
            org_id=principal.user.org_id,
            user_id=principal.user.id,
            title=payload.question[:80],
        )
        db.add(conversation)
        await db.flush()

    user_message = Message(conversation_id=conversation.id, role=MessageRole.USER, content=payload.question)
    db.add(user_message)
    await db.commit()

    async def event_stream():
        def sse(event: str, data: dict) -> str:
            return f"event: {event}\ndata: {json.dumps(data)}\n\n"

        yield sse("conversation", {"conversation_id": str(conversation.id)})

        # Coordinator: a deterministic (non-AI) routing decision between the two capabilities that
        # exist so far — see docs/adr/002-agent-coordinator.md. Simple lookups stay on the direct
        # retrieval path; this only branches when the question is plainly about project/task records.
        is_project_question = await looks_like_project_question(db, principal, payload.question)
        agent_name = "project" if is_project_question else "knowledge"
        run = await start_run(db, principal, agent=agent_name, task_summary=payload.question, conversation_id=conversation.id)
        yield sse("agent", {"agent": agent_name, "run_id": str(run.id)})

        if is_project_question:
            async for event in _run_project_agent(db, principal, run, conversation.id, payload.question, sse):
                yield event
            return

        async for event in _run_knowledge_agent(db, principal, run, conversation.id, payload.question, sse):
            yield event

    return StreamingResponse(event_stream(), media_type="text/event-stream")


async def _run_knowledge_agent(db, principal, run, conversation_id, question, sse):
    try:
        embedder = get_embedding_provider()
        query_embedding = (await embedder.embed([question]))[0]
        log_tool_call(run, "embed_query", f"model={embedder.name}:{getattr(embedder, 'model', getattr(embedder, 'dimensions', ''))}")
    except ProviderError as exc:
        await finish_run(db, run, status=AgentRunStatus.FAILED, error_message=str(exc))
        yield sse("error", {"message": str(exc)})
        return

    chunks = await retrieve(db, principal, query_embedding)
    log_tool_call(run, "search_documents", f"{len(chunks)} chunk(s) above relevance threshold")
    evidence_note = _knowledge_evidence_note(chunks)

    if not chunks:
        answer = (
            "I couldn't find any indexed company documents relevant to this question. "
            "Try rephrasing, or check with the document owner if you expect this to be covered."
        )
        yield sse("delta", {"text": answer})
        await _persist_answer(db, conversation_id, answer, evidence_note, [], None, None, None)
        await finish_run(db, run, status=AgentRunStatus.SUCCEEDED, result_summary=evidence_note)
        yield sse("done", {"evidence_note": evidence_note, "citations": [], "run_id": str(run.id)})
        return

    try:
        chat_provider = get_chat_provider()
    except ProviderError as exc:
        await finish_run(db, run, status=AgentRunStatus.FAILED, error_message=str(exc))
        yield sse("error", {"message": str(exc)})
        return

    user_prompt = _build_knowledge_prompt(question, chunks)
    full_text, prompt_tokens, completion_tokens = "", None, None
    try:
        async for piece in chat_provider.stream_chat(KNOWLEDGE_SYSTEM_PROMPT, user_prompt):
            if piece.delta:
                full_text += piece.delta
                yield sse("delta", {"text": piece.delta})
            if piece.done:
                prompt_tokens, completion_tokens = piece.prompt_tokens, piece.completion_tokens
    except ProviderError as exc:
        await finish_run(db, run, status=AgentRunStatus.FAILED, error_message=str(exc))
        yield sse("error", {"message": str(exc)})
        return

    log_tool_call(run, "generate_answer", f"model={getattr(chat_provider, 'model', '')}")

    citations_payload = [
        {
            "kind": "document",
            "document_id": c.document_id,
            "version_id": c.version_id,
            "chunk_id": c.chunk_id,
            "title": c.document_title,
            "version_number": c.version_number,
            "similarity": round(c.similarity, 3),
            "excerpt": c.content[:400],
        }
        for c in chunks
    ]

    await _persist_answer(db, conversation_id, full_text, evidence_note, chunks, getattr(chat_provider, "model", None), prompt_tokens, completion_tokens)
    await finish_run(
        db, run, status=AgentRunStatus.SUCCEEDED, model_used=getattr(chat_provider, "model", None),
        prompt_tokens=prompt_tokens, completion_tokens=completion_tokens, result_summary=evidence_note,
    )
    yield sse("done", {"evidence_note": evidence_note, "citations": citations_payload, "run_id": str(run.id)})


async def _run_project_agent(db, principal, run, conversation_id, question, sse):
    context, references = await gather_project_context(db, principal, question)
    log_tool_call(run, "query_projects", f"{len(references)} record(s) matched")
    evidence_note = (
        f"Supported by {len(references)} project/task record(s)." if references else "No matching project records found."
    )

    if not references:
        answer = "I couldn't find any project or task records matching this question."
        yield sse("delta", {"text": answer})
        await _persist_project_answer(db, conversation_id, answer, evidence_note, [], None, None, None)
        await finish_run(db, run, status=AgentRunStatus.SUCCEEDED, result_summary=evidence_note)
        yield sse("done", {"evidence_note": evidence_note, "citations": [], "run_id": str(run.id)})
        return

    try:
        chat_provider = get_chat_provider()
    except ProviderError as exc:
        await finish_run(db, run, status=AgentRunStatus.FAILED, error_message=str(exc))
        yield sse("error", {"message": str(exc)})
        return

    user_prompt = _build_project_prompt(question, context)
    full_text, prompt_tokens, completion_tokens = "", None, None
    try:
        async for piece in chat_provider.stream_chat(PROJECT_SYSTEM_PROMPT, user_prompt):
            if piece.delta:
                full_text += piece.delta
                yield sse("delta", {"text": piece.delta})
            if piece.done:
                prompt_tokens, completion_tokens = piece.prompt_tokens, piece.completion_tokens
    except ProviderError as exc:
        await finish_run(db, run, status=AgentRunStatus.FAILED, error_message=str(exc))
        yield sse("error", {"message": str(exc)})
        return

    log_tool_call(run, "generate_summary", f"model={getattr(chat_provider, 'model', '')}")

    citations_payload = [
        {"kind": "project_task", "project_id": r.project_id, "task_id": r.task_id, "title": r.title, "excerpt": r.excerpt}
        for r in references
    ]

    await _persist_project_answer(db, conversation_id, full_text, evidence_note, references, getattr(chat_provider, "model", None), prompt_tokens, completion_tokens)
    await finish_run(
        db, run, status=AgentRunStatus.SUCCEEDED, model_used=getattr(chat_provider, "model", None),
        prompt_tokens=prompt_tokens, completion_tokens=completion_tokens, result_summary=evidence_note,
    )
    yield sse("done", {"evidence_note": evidence_note, "citations": citations_payload, "run_id": str(run.id)})


async def _persist_answer(db, conversation_id, text, evidence_note, chunks, model_used, prompt_tokens, completion_tokens):
    message = Message(
        conversation_id=conversation_id, role=MessageRole.ASSISTANT, content=text, evidence_note=evidence_note,
        model_used=model_used, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
    )
    db.add(message)
    await db.flush()
    for c in chunks:
        db.add(Citation(message_id=message.id, kind="document", document_id=c.document_id, version_id=c.version_id, chunk_id=c.chunk_id, similarity=c.similarity, excerpt=c.content[:400]))
    await db.commit()


async def _persist_project_answer(db, conversation_id, text, evidence_note, references, model_used, prompt_tokens, completion_tokens):
    message = Message(
        conversation_id=conversation_id, role=MessageRole.ASSISTANT, content=text, evidence_note=evidence_note,
        model_used=model_used, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
    )
    db.add(message)
    await db.flush()
    for r in references:
        db.add(Citation(message_id=message.id, kind="project_task", project_id=uuid.UUID(r.project_id), task_id=uuid.UUID(r.task_id) if r.task_id else None, excerpt=r.excerpt))
    await db.commit()


@router.get("/conversations", response_model=list[ConversationOut])
async def list_conversations(
    principal: Principal = Depends(get_current_principal), db: AsyncSession = Depends(get_db)
) -> list[ConversationOut]:
    rows = (
        (await db.execute(select(Conversation).where(Conversation.user_id == principal.user.id).order_by(Conversation.updated_at.desc())))
        .scalars()
        .all()
    )
    return [ConversationOut.model_validate(r) for r in rows]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
async def get_conversation(
    conversation_id: uuid.UUID,
    principal: Principal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetailOut:
    conversation = await db.get(Conversation, conversation_id)
    if not conversation or conversation.user_id != principal.user.id:
        raise HTTPException(404, "Conversation not found.")

    messages = (
        (await db.execute(select(Message).where(Message.conversation_id == conversation_id).order_by(Message.created_at)))
        .scalars()
        .all()
    )
    return ConversationDetailOut(
        id=conversation.id, title=conversation.title, created_at=conversation.created_at, updated_at=conversation.updated_at,
        messages=[await _serialize_message(db, m) for m in messages],
    )


async def _serialize_message(db: AsyncSession, message: Message):
    from app.models.document import Document, DocumentVersion
    from app.models.project import Project, ProjectTask

    citations = (await db.execute(select(Citation).where(Citation.message_id == message.id))).scalars().all()
    citation_out = []
    for c in citations:
        if c.kind == "project_task":
            project = await db.get(Project, c.project_id) if c.project_id else None
            task = await db.get(ProjectTask, c.task_id) if c.task_id else None
            citation_out.append({
                "kind": "project_task",
                "project_id": c.project_id,
                "task_id": c.task_id,
                "title": f"{project.name if project else '(deleted project)'}" + (f" — {task.title}" if task else ""),
                "excerpt": c.excerpt,
            })
        else:
            document = await db.get(Document, c.document_id) if c.document_id else None
            version = await db.get(DocumentVersion, c.version_id) if c.version_id else None
            citation_out.append({
                "kind": "document",
                "document_id": c.document_id,
                "version_id": c.version_id,
                "chunk_id": c.chunk_id,
                "title": document.title if document else "(deleted document)",
                "version_number": version.version_number if version else 0,
                "similarity": c.similarity,
                "excerpt": c.excerpt,
            })
    return {
        "id": message.id, "role": message.role, "content": message.content, "evidence_note": message.evidence_note,
        "model_used": message.model_used, "created_at": message.created_at, "citations": citation_out,
    }
