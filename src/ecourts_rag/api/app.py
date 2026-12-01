"""HTTP API for the UI workstream (R29, R30, R10, R16, R17, R28). Local use only.

Run: `uv run rag serve` (http://127.0.0.1:8000, OpenAPI at /docs and /openapi.json).
"""

import json
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import FastAPI, Path, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import Engine, extract, func, select, text
from sqlalchemy.orm import Session

from ecourts_rag.answer.models import DISCLAIMER, Answer
from ecourts_rag.answer.service import AnswerService
from ecourts_rag.api.schemas import (
    MAX_PARAGRAPH_RANGE,
    SAFE_ID,
    CaseDetail,
    CasePage,
    CaseSummary,
    ChatRequest,
    ChatResponse,
    Count,
    ErrorResponse,
    FeedbackIn,
    FeedbackOut,
    HealthOut,
    ListedCitationOut,
    ParagraphOut,
    ParagraphRange,
    SessionDetail,
    SessionOut,
    SessionPage,
    StatsOut,
    TurnOut,
)
from ecourts_rag.audit import AuditLog, answer_to_json
from ecourts_rag.ingest.loader import paragraph_id
from ecourts_rag.llm.client import LLMError, ServiceBusy
from ecourts_rag.retrieval.search import Filters
from ecourts_rag.sessions import SessionInfo, SessionStore
from ecourts_rag.store.models import AuditRecord, Case, Chunk, Feedback, ListedCitation, Paragraph

FEEDBACK_THANKS = (
    "Thanks. Feedback goes to the project team for review. "
    "It does not change answers automatically."
)
STATS_NOTE = "Counts describe this sample of indexed judgments only, not Indian courts in general."


@dataclass
class AppDeps:
    engine: Engine
    service: AnswerService | None  # None when the LLM is not configured
    audit: AuditLog
    sessions: SessionStore
    embedder_name: str
    cors_origins: list[str]


def _error(status: int, code: str, message: str) -> JSONResponse:
    body = ErrorResponse(error=code, message=message, disclaimer=DISCLAIMER)
    return JSONResponse(status_code=status, content=body.model_dump())


ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorResponse},
    502: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


def _summary(c: Case) -> CaseSummary:
    return CaseSummary(
        case_id=c.case_id,
        title=c.title,
        court=c.court,
        decision_date=c.decision_date,
        case_type=c.case_type,
        category=c.category,
        outcome=c.outcome,
        language_original=c.language_original,
        is_translation=c.language_original != "en",
    )


def create_app(deps: AppDeps) -> FastAPI:
    app = FastAPI(
        title="e-Courts aligned summariser: RAG API",
        version="0.1.0",
        description="Grounded answers over public court judgments. Every answer is "
        "AI-generated and is not legal advice.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=deps.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    # --- chat --------------------------------------------------------------------------

    def run_chat(req: ChatRequest) -> tuple[Answer | None, str, JSONResponse | None]:
        """Shared by /chat and /chat/stream so both give the same answer (R30)."""
        session_id = req.session_id or uuid.uuid4().hex
        filters_dict = req.filters.model_dump()
        if req.session_id and not deps.sessions.exists(req.session_id):
            return (
                None,
                session_id,
                _error(
                    404, "session_not_found", "No such chat. Start a new one with POST /sessions."
                ),
            )
        if deps.service is None:
            return None, session_id, _error(503, "llm_not_configured", "LLM_MODEL is not set.")
        history = deps.sessions.history(req.session_id) if req.session_id else []
        start = time.perf_counter()
        try:
            answer = deps.service.answer(
                req.question,
                filters=Filters(case_id=req.case_id, **filters_dict),
                history=history,
            )
        except ServiceBusy:
            return None, session_id, _error(503, "service_busy", "The service is busy. Retry.")
        except LLMError:
            return None, session_id, _error(502, "llm_error", "The language model failed.")
        except ValueError as e:
            return None, session_id, _error(422, "invalid_question", str(e))
        latency_ms = int((time.perf_counter() - start) * 1000)
        deps.audit.write(
            answer,
            question=req.question,
            filters={"case_id": req.case_id, **filters_dict},
            session_id=session_id,
            latency_ms=latency_ms,
        )
        # Every turn is kept (answered, abstained or refused) so the chat reads back in full.
        stored = {**answer_to_json(answer), "session_id": session_id}
        deps.sessions.append(session_id, req.question.strip(), stored, answer)
        return answer, session_id, None

    def to_response(answer: Answer, session_id: str) -> ChatResponse:
        return ChatResponse.model_validate({**answer_to_json(answer), "session_id": session_id})

    # --- chat sessions ---------------------------------------------------------------------

    def session_out(info: SessionInfo) -> SessionOut:
        return SessionOut(
            session_id=info.session_id,
            title=info.title,
            created_at=info.created_at,
            updated_at=info.updated_at,
            turn_count=info.turn_count,
        )

    @app.post("/sessions", response_model=SessionOut, status_code=201)
    def new_session() -> SessionOut:
        """Start a new chat. Send the returned session_id with each /chat question."""
        return session_out(deps.sessions.create())

    @app.get("/sessions", response_model=SessionPage)
    def list_sessions(
        page: Annotated[int, Query(ge=1, le=10_000)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> SessionPage:
        """Previous chats, most recently used first."""
        items, total = deps.sessions.recent(page=page, page_size=page_size)
        return SessionPage(
            items=[session_out(i) for i in items], total=total, page=page, page_size=page_size
        )

    @app.get("/sessions/{session_id}", response_model=SessionDetail, responses=ERROR_RESPONSES)
    def get_session(
        session_id: Annotated[str, Path(pattern=SAFE_ID)],
    ) -> SessionDetail | JSONResponse:
        """Read a chat back: every question with the answer exactly as it was shown."""
        info = deps.sessions.info(session_id)
        if info is None:
            return _error(404, "session_not_found", f"No chat {session_id}.")
        turns = [
            TurnOut(
                turn=t.turn,
                question=t.question,
                status=t.status,
                answer=ChatResponse.model_validate(t.answer) if t.answer else None,
                created_at=t.created_at,
            )
            for t in deps.sessions.turns(session_id)
        ]
        return SessionDetail(**session_out(info).model_dump(), turns=turns)

    @app.post("/chat", response_model=ChatResponse, responses=ERROR_RESPONSES)
    def chat(req: ChatRequest) -> ChatResponse | JSONResponse:
        """Ask a question. Returns a guarded answer with paragraph citations."""
        answer, session_id, err = run_chat(req)
        if err is not None or answer is None:
            return err or _error(500, "internal", "No answer.")
        return to_response(answer, session_id)

    @app.post("/chat/stream", responses={200: {"content": {"text/event-stream": {}}}})
    def chat_stream(req: ChatRequest) -> StreamingResponse:
        """Server-sent events. `status` first, then one `answer` (or `error`) event. The
        answer is sent whole, after the guardrails run: raw model text is never streamed."""

        def events() -> Iterator[str]:
            yield f"event: status\ndata: {json.dumps({'state': 'checking'})}\n\n"
            answer, session_id, err = run_chat(req)
            if err is not None or answer is None:
                body = err.body if err is not None else b"{}"
                yield f"event: error\ndata: {bytes(body).decode()}\n\n"
                return
            yield f"event: answer\ndata: {to_response(answer, session_id).model_dump_json()}\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    # --- cases ---------------------------------------------------------------------------

    @app.get("/cases", response_model=CasePage)
    def list_cases(
        court: Annotated[str | None, Query(max_length=200)] = None,
        case_type: Annotated[str | None, Query(max_length=32)] = None,
        category: Annotated[str | None, Query(max_length=200)] = None,
        outcome: Annotated[str | None, Query(max_length=32)] = None,
        language: Annotated[str | None, Query(pattern=r"^[a-z]{2,3}$")] = None,
        year_from: Annotated[int | None, Query(ge=1800, le=2200)] = None,
        year_to: Annotated[int | None, Query(ge=1800, le=2200)] = None,
        q: Annotated[str | None, Query(max_length=200, description="Title contains")] = None,
        page: Annotated[int, Query(ge=1, le=10_000)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> CasePage:
        where = []
        if court:
            where.append(Case.court.ilike(f"%{court}%"))
        if case_type:
            where.append(Case.case_type == case_type)
        if category:
            where.append(Case.category == category)
        if outcome:
            where.append(Case.outcome == outcome)
        if language:
            where.append(Case.language_original == language)
        if year_from:
            where.append(extract("year", Case.decision_date) >= year_from)
        if year_to:
            where.append(extract("year", Case.decision_date) <= year_to)
        if q:
            where.append(Case.title.ilike(f"%{q}%"))
        with Session(deps.engine) as s:
            total = s.scalar(select(func.count()).select_from(Case).where(*where)) or 0
            rows = s.scalars(
                select(Case)
                .where(*where)
                .order_by(Case.decision_date.desc(), Case.case_id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
            items = [_summary(c) for c in rows]
        return CasePage(items=items, total=total, page=page, page_size=page_size)

    @app.get("/cases/{case_id}", response_model=CaseDetail, responses=ERROR_RESPONSES)
    def get_case(
        case_id: Annotated[str, Path(pattern=SAFE_ID)],
    ) -> CaseDetail | JSONResponse:
        """Case metadata, the AI-generated summary (R16) and the citation list."""
        with Session(deps.engine) as s:
            c = s.get(Case, case_id)
            if c is None:
                return _error(404, "not_found", f"No case {case_id}.")
            n_paras = (
                s.scalar(
                    select(func.count()).select_from(Paragraph).where(Paragraph.case_id == case_id)
                )
                or 0
            )
            cites = s.scalars(
                select(ListedCitation)
                .where(ListedCitation.case_id == case_id)
                .order_by(ListedCitation.paragraph, ListedCitation.id)
            ).all()
            return CaseDetail(
                **_summary(c).model_dump(),
                bench=list(c.bench),
                case_number=c.case_number,
                neutral_citation=c.neutral_citation,
                statutes=list(c.statutes),
                translation_method=c.translation_method,
                source_url=c.source_url,
                summary=c.summary,
                summary_ai_generated=c.summary_method.strip().lower() != "written by hand",
                summary_method=c.summary_method,
                paragraph_count=n_paras,
                citations=[
                    ListedCitationOut(
                        text=x.text,
                        kind=x.kind,
                        paragraph=x.paragraph,
                        found_in_text=x.found_in_text,
                    )
                    for x in cites
                ],
                disclaimer=DISCLAIMER,
            )

    @app.get(
        "/cases/{case_id}/paragraphs", response_model=ParagraphRange, responses=ERROR_RESPONSES
    )
    def get_paragraph_range(
        case_id: Annotated[str, Path(pattern=SAFE_ID)],
        start: Annotated[int, Query(alias="from", ge=0, le=100_000)] = 0,
        end: Annotated[int | None, Query(alias="to", ge=0, le=100_000)] = None,
    ) -> ParagraphRange | JSONResponse:
        """Paragraphs `from`..`to` (inclusive) of one judgment, at most 200 per call, so the UI
        can open a whole judgment without one request per paragraph. `to` defaults to
        `from` + 199. Follow `next_from` for the rest."""
        last = start + MAX_PARAGRAPH_RANGE - 1 if end is None else end
        if last < start:
            return _error(422, "invalid_range", "`to` must not be less than `from`.")
        if last - start + 1 > MAX_PARAGRAPH_RANGE:
            return _error(
                422,
                "range_too_large",
                f"Ask for at most {MAX_PARAGRAPH_RANGE} paragraphs at a time.",
            )
        with Session(deps.engine) as s:
            c = s.get(Case, case_id)
            if c is None:
                return _error(404, "not_found", f"No case {case_id}.")
            rows = s.scalars(
                select(Paragraph)
                .where(Paragraph.case_id == case_id, Paragraph.n >= start, Paragraph.n <= last)
                .order_by(Paragraph.n)
            ).all()
            next_from = s.scalar(
                select(func.min(Paragraph.n)).where(
                    Paragraph.case_id == case_id, Paragraph.n > last
                )
            )
            count = (
                s.scalar(
                    select(func.count()).select_from(Paragraph).where(Paragraph.case_id == case_id)
                )
                or 0
            )
            is_tr = c.language_original != "en"
            return ParagraphRange(
                case_id=case_id,
                is_translation=is_tr,
                source_url=c.source_url,
                paragraph_count=count,
                items=[
                    ParagraphOut(
                        paragraph_id=p.paragraph_id,
                        case_id=case_id,
                        n=p.n,
                        text=p.text,
                        is_translation=is_tr,
                        source_url=c.source_url,
                    )
                    for p in rows
                ],
                next_from=next_from,
            )

    @app.get(
        "/cases/{case_id}/paragraphs/{n}", response_model=ParagraphOut, responses=ERROR_RESPONSES
    )
    def get_paragraph(
        case_id: Annotated[str, Path(pattern=SAFE_ID)],
        n: Annotated[int, Path(ge=0, le=100_000)],
    ) -> ParagraphOut | JSONResponse:
        """One paragraph, so the UI can show the source of a citation (R15)."""
        with Session(deps.engine) as s:
            row = s.execute(
                select(Paragraph, Case.language_original, Case.source_url)
                .join(Case, Case.case_id == Paragraph.case_id)
                .where(Paragraph.paragraph_id == paragraph_id(case_id, n))
            ).first()
            if row is None:
                return _error(404, "not_found", f"No paragraph {n} in case {case_id}.")
            p, lang, url = row
            return ParagraphOut(
                paragraph_id=p.paragraph_id,
                case_id=p.case_id,
                n=p.n,
                text=p.text,
                is_translation=lang != "en",
                source_url=url,
            )

    # --- feedback (G15) and problem reports (contestability) -------------------------------

    @app.post("/feedback", response_model=FeedbackOut, status_code=201, responses=ERROR_RESPONSES)
    def post_feedback(body: FeedbackIn) -> FeedbackOut | JSONResponse:
        """A thumb on one sentence, or a problem report, for an answer this API gave. Stored
        with the answer's request_id for review against the audit log. No identity is stored,
        and feedback never changes answers automatically (G13 is deliberately not done)."""
        with Session(deps.engine) as s:
            rec = s.get(AuditRecord, body.request_id)
            if rec is None:
                return _error(
                    404, "unknown_request", f"No answer with request_id {body.request_id}."
                )
            sentences = rec.final_answer.get("sentences")
            n_sentences = len(sentences) if isinstance(sentences, list) else 0
            if body.sentence is not None and body.sentence >= n_sentences:
                return _error(
                    422,
                    "invalid_sentence",
                    f"That answer has {n_sentences} sentences; sentence is 0-based.",
                )
            fb = Feedback(
                request_id=body.request_id,
                kind=body.kind,
                sentence=body.sentence,
                value=body.value,
                category=body.category,
                comment=(body.comment or "").strip() or None,
            )
            s.add(fb)
            s.commit()
            return FeedbackOut(
                feedback_id=fb.id,
                request_id=fb.request_id,
                created_at=fb.created_at,
                message=FEEDBACK_THANKS,
            )

    # --- stats and health ----------------------------------------------------------------

    @app.get("/stats", response_model=StatsOut)
    def stats() -> StatsOut:
        """Counts for the statistical insights view (R10)."""

        def counts(s: Session, col: Any) -> list[Count]:
            rows = s.execute(
                select(col, func.count()).group_by(col).order_by(func.count().desc(), col)
            ).all()
            return [Count(key=str(k), count=v) for k, v in rows]

        with Session(deps.engine) as s:
            total = s.scalar(select(func.count()).select_from(Case)) or 0
            year = extract("year", Case.decision_date).label("year")
            years = s.execute(select(year, func.count()).group_by(year).order_by(year)).all()
            return StatsOut(
                total_cases=total,
                by_case_type=counts(s, Case.case_type),
                by_category=counts(s, Case.category),
                by_court=counts(s, Case.court),
                by_year=[Count(key=str(int(y)), count=c) for y, c in years],
                by_language=counts(s, Case.language_original),
                by_outcome=counts(s, Case.outcome),
                note=STATS_NOTE,
            )

    @app.get("/health", response_model=HealthOut)
    def health() -> HealthOut:
        try:
            with Session(deps.engine) as s:
                s.execute(text("SELECT 1"))
                cases = s.scalar(select(func.count()).select_from(Case)) or 0
                chunks = s.scalar(select(func.count()).select_from(Chunk)) or 0
            db_ok = True
        except Exception:
            db_ok, cases, chunks = False, 0, 0
        ok = db_ok and deps.service is not None and chunks > 0
        return HealthOut(
            status="ok" if ok else "degraded",
            database=db_ok,
            cases=cases,
            chunks=chunks,
            embedder=deps.embedder_name,
            llm_configured=deps.service is not None,
        )

    return app


def app_from_env() -> FastAPI:
    """Factory used by `rag serve`: builds every dependency from settings."""
    from ecourts_rag.cli import build_service
    from ecourts_rag.config import get_settings
    from ecourts_rag.etl.embedder import get_embedder
    from ecourts_rag.store.db import make_engine

    st = get_settings()
    engine = make_engine(st.database_url)
    embedder = get_embedder(st.embedder)
    try:
        service = build_service(st, engine, embedder)
    except LLMError:
        service = None
    return create_app(
        AppDeps(
            engine=engine,
            service=service,
            audit=AuditLog(engine),
            sessions=SessionStore(engine),
            embedder_name=embedder.name,
            cors_origins=[o.strip() for o in st.cors_origins.split(",") if o.strip()],
        )
    )
