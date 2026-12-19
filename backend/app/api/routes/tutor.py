from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.deps import DatabaseSession, OptionalUser
from app.core.config import get_settings
from app.db.models import User
from app.models.api import TutorRequest
from app.services import own_modules, rag
from app.services.progress import build_snapshot
from app.services.tutor import (
    TutorContext,
    build_messages,
    circuit_digest,
    classify,
    gather,
    offline_answer,
    tutor_meta,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/tutor", tags=["tutor"])

SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _event(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


async def _stream_offline(text: str, reason: str | None = None) -> AsyncIterator[str]:
    words = text.split(" ")
    buffer: list[str] = []
    for index, word in enumerate(words):
        buffer.append(word)
        if len(buffer) >= 4 or index == len(words) - 1:
            yield _event({"type": "delta", "text": " ".join(buffer) + " "})
            buffer = []
            await asyncio.sleep(0.02)
    yield _event({"type": "done", "source": "offline", "reason": reason})


def _ground(request: TutorRequest, session: DatabaseSession, user: User | None) -> TutorContext:
    """
    The course passages and the learner's record an answer is built on.

    Done before the response starts streaming: the database session belongs to
    the request, and nothing inside the stream may depend on it still being open.
    A failure here costs the grounding, never the answer.
    """
    snapshot = None
    extra = None
    if user is not None:
        try:
            snapshot = build_snapshot(session, user)
            # Their professors' own modules: searchable only by those who can open them.
            extra = own_modules.passages_for(session, user)
        except Exception as error:  # a record we cannot read
            logger.warning("tutor could not read the learner's record: %s", error)
    try:
        return gather(
            request.prompt,
            lesson_id=request.lesson_id,
            challenge_slug=request.challenge_slug,
            page=request.page,
            history=[turn.model_dump() for turn in request.history],
            snapshot=snapshot,
            user=user,
            extra=extra,
        )
    except Exception as error:  # retrieval must never break the tutor
        logger.warning("tutor retrieval failed, answering ungrounded: %s", error)
        return TutorContext()


async def _stream_openai(request: TutorRequest, grounded: TutorContext) -> AsyncIterator[str]:
    settings = get_settings()
    messages = build_messages(
        request.prompt,
        request.circuit,
        request.lesson_id,
        [turn.model_dump() for turn in request.history],
        request.challenge_slug,
        grounded,
    )

    try:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
        stream = await client.chat.completions.create(
            model=settings.openai_model,
            messages=messages,
            temperature=settings.openai_temperature,
            max_tokens=settings.openai_max_tokens,
            stream=True,
        )
    except Exception as error:
        logger.warning(
            "tutor model call failed, falling back to the read-out "
            "(model=%s, base_url=%s): %s",
            settings.openai_model,
            settings.openai_base_url or "default (OpenAI)",
            error,
        )
        async for chunk in _stream_offline(
            offline_answer(
                request.prompt,
                request.circuit,
                request.lesson_id,
                request.challenge_slug,
                grounded,
            ),
            reason=f"model unavailable: {error}",
        ):
            yield chunk
        return

    produced = False
    try:
        async for event in stream:
            if not event.choices:
                continue
            delta = event.choices[0].delta
            text = getattr(delta, "content", None)
            if text:
                produced = True
                yield _event({"type": "delta", "text": text})
    except asyncio.CancelledError:
        raise
    except Exception as error:
        if not produced:
            async for chunk in _stream_offline(
                offline_answer(
                request.prompt,
                request.circuit,
                request.lesson_id,
                request.challenge_slug,
                grounded,
            ),
                reason=f"stream broke: {error}",
            ):
                yield chunk
            return
        yield _event({"type": "error", "message": str(error)})

    yield _event({"type": "done", "source": "openai", "model": settings.openai_model})


@router.post("/ask")
async def ask(
    request: TutorRequest, session: DatabaseSession, user: OptionalUser
) -> StreamingResponse:
    settings = get_settings()
    grounded = _ground(request, session, user)

    async def generator() -> AsyncIterator[str]:
        yield _event(
            {
                "type": "meta",
                "live": settings.tutor_live,
                "model": settings.openai_model if settings.tutor_live else "local read-out",
                "looking": tutor_meta(request.circuit, request.lesson_id),
                # What the answer is grounded in, numbered as the answer cites it.
                "sources": grounded.sources(),
                "personalised": grounded.brief is not None,
            }
        )
        if settings.tutor_live:
            async for chunk in _stream_openai(request, grounded):
                yield chunk
        else:
            async for chunk in _stream_offline(
                offline_answer(
                request.prompt,
                request.circuit,
                request.lesson_id,
                request.challenge_slug,
                grounded,
            ),
                reason="OPENAI_API_KEY is not set on the server",
            ):
                yield chunk

    return StreamingResponse(
        generator(), media_type="text/event-stream", headers=SSE_HEADERS
    )


@router.post("/explain")
async def explain(
    request: TutorRequest, session: DatabaseSession, user: OptionalUser
) -> dict[str, Any]:
    grounded = _ground(request, session, user)
    return {
        "reading": classify(request.circuit) if request.circuit else None,
        "digest": circuit_digest(request.circuit),
        "answer": offline_answer(
            request.prompt, request.circuit, request.lesson_id, request.challenge_slug, grounded
        ),
        "sources": grounded.sources(),
        "personalised": grounded.brief is not None,
        "live": get_settings().tutor_live,
        "looking": tutor_meta(request.circuit, request.lesson_id),
    }


@router.get("/retrieve")
async def retrieve(q: str, k: int = 5, page: str | None = None) -> dict[str, Any]:
    """
    What the tutor would retrieve for a question, with scores.

    For checking the retrieval over HTTP rather than by reading prompts: the
    same index and the same options the tutor uses, without the model.
    """
    module, algorithm = rag.page_context(page)
    hits = rag.search(
        q[:500], k=max(1, min(k, 10)), prefer_module=module, prefer_algorithm=algorithm
    )
    return {
        "query": q[:500],
        "passages": len(rag.course_index().passages),
        "hits": [
            {**rag.source_card(number, hit.passage), "score": hit.score}
            for number, hit in enumerate(hits, start=1)
        ],
    }


@router.get("/status")
async def status() -> dict[str, Any]:
    settings = get_settings()
    return {
        "live": settings.tutor_live,
        "model": settings.openai_model if settings.tutor_live else None,
        # What is configured, reported whether or not it is usable. `model` above
        # keeps its old shape for the site, which reads it to label the panel;
        # these two exist so a misconfiguration can be diagnosed over HTTP
        # instead of by reading the server log.
        "configured_model": settings.openai_model,
        "configured_base_url": settings.openai_base_url or "default (OpenAI)",
        "has_key": bool(settings.openai_api_key),
        "fallback": "deterministic circuit read-out computed with Qiskit",
        "retrieval": {
            "method": "BM25 over the course's own lessons, labs and walkthroughs",
            "passages": len(rag.course_index().passages),
        },
    }
