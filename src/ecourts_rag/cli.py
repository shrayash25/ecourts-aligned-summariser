"""Command line: `rag db-upgrade`, `rag etl`, `rag search`, `rag ask`, `rag serve`."""

import json
from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy import Engine

from ecourts_rag.answer.service import AnswerService
from ecourts_rag.config import Settings, get_settings
from ecourts_rag.etl.embedder import Embedder, get_embedder
from ecourts_rag.etl.pipeline import run_etl
from ecourts_rag.guardrails.claims import ClaimChecker, LexicalClaimChecker, LLMJudgeClaimChecker
from ecourts_rag.llm.client import LLMClient, LLMError
from ecourts_rag.llm.pg_cache import PgCache
from ecourts_rag.llm.pg_usage import PgUsage, estimated_cost, usage_summary
from ecourts_rag.retrieval.search import Filters, Retriever
from ecourts_rag.store.db import make_engine
from ecourts_rag.store.migrate import upgrade

app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.command("db-upgrade")
def db_upgrade() -> None:
    """Apply all database migrations."""
    upgrade(get_settings().database_url)
    typer.echo("database is at the latest migration")


@app.command()
def etl(
    cases_dir: Annotated[Path, typer.Option(help="Folder with one sub-folder per case")],
    report: Annotated[Path, typer.Option(help="Where to write the JSON report")] = Path(
        "reports/etl-report.json"
    ),
    prune: Annotated[bool, typer.Option(help="Delete stored cases not in cases_dir")] = False,
) -> None:
    """Validate, chunk, embed and load every case package (safe to re-run)."""
    st = get_settings()
    result = run_etl(
        make_engine(st.database_url),
        cases_dir,
        get_embedder(st.embedder),
        min_words=st.chunk_min_words,
        max_words=st.chunk_max_words,
        prune=prune,
    )
    report.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "inserted": result.inserted,
        "updated": result.updated,
        "unchanged": result.unchanged,
        "rejected": result.rejected,
        "removed": result.removed,
        **result.report.to_dict(),
    }
    report.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    typer.echo(
        f"inserted {len(result.inserted)}, updated {len(result.updated)}, "
        f"unchanged {len(result.unchanged)}, rejected {len(result.rejected)}, "
        f"removed {len(result.removed)}; report: {report}"
    )
    for issue in result.report.issues:
        typer.echo(f"  {issue.severity:7} {issue.case_id}  {issue.field}: {issue.message}")
    if result.rejected:
        raise typer.Exit(code=1)


@app.command()
def search(
    question: str,
    case_id: Annotated[str | None, typer.Option(help="Single-case mode")] = None,
    top_k: Annotated[int, typer.Option()] = 5,
) -> None:
    """Show the top chunks for a question (debug tool)."""
    st = get_settings()
    retriever = Retriever(
        make_engine(st.database_url), get_embedder(st.embedder), candidates=st.retrieval_candidates
    )
    for r in retriever.search(question, filters=Filters(case_id=case_id), top_k=top_k):
        typer.echo(f"{r.score:.4f}  {r.chunk_id}  kw={r.keyword_rank} vec={r.vector_rank}")
        typer.echo(f"        {r.text[:160].replace(chr(10), ' ')}")


def make_claim_checker(st: Settings, engine: Engine) -> ClaimChecker | None:
    if st.claim_checker == "off":
        return None
    if st.claim_checker == "lexical":
        return LexicalClaimChecker(min_overlap=st.claim_min_overlap)
    judge = LLMClient(
        base_url=st.judge_base_url or st.llm_base_url,
        api_key=st.judge_api_key or st.llm_api_key,
        model=st.judge_model or st.llm_model,
        cache=PgCache(engine),
        usage=PgUsage(engine),
        timeout=st.llm_timeout_seconds,
        max_retries=st.llm_max_retries,
    )
    return LLMJudgeClaimChecker(judge)


def build_service(st: Settings, engine: Engine, embedder: Embedder | None = None) -> AnswerService:
    """The guarded answer service from settings. Raises LLMError if the LLM is not set."""
    llm = LLMClient(
        base_url=st.llm_base_url,
        api_key=st.llm_api_key,
        model=st.llm_model,
        cache=PgCache(engine),
        usage=PgUsage(engine),
        timeout=st.llm_timeout_seconds,
        max_retries=st.llm_max_retries,
    )
    retriever = Retriever(
        engine, embedder or get_embedder(st.embedder), candidates=st.retrieval_candidates
    )
    return AnswerService(
        retriever,
        llm,
        top_k=st.retrieval_top_k,
        min_similarity=st.guard_min_similarity,
        claim_checker=make_claim_checker(st, engine),
    )


@app.command()
def usage() -> None:
    """Show LLM calls, tokens and spend (actual, and estimated at paid-tier prices)."""
    from sqlalchemy import func, select

    from ecourts_rag.store.db import session_scope
    from ecourts_rag.store.models import AuditRecord, LLMUsageRow

    st = get_settings()
    engine = make_engine(st.database_url)
    lines = usage_summary(engine)
    if not lines:
        typer.echo("No LLM calls recorded yet.")
    for x in lines:
        typer.echo(
            f"{x.model:28} {x.purpose:14} {x.outcome:14} calls={x.calls:<5} "
            f"in={x.prompt_tokens:<8} out={x.completion_tokens}"
        )
    ok_calls = sum(x.calls for x in lines if x.outcome == "ok")
    cached = sum(x.calls for x in lines if x.outcome == "cached")
    est = estimated_cost(lines, st.llm_price_input_per_m, st.llm_price_output_per_m)
    typer.echo(f"\nBilled provider calls: {ok_calls}. Served from cache (free): {cached}.")
    typer.echo(
        f"Estimated at paid-tier prices (${st.llm_price_input_per_m}/1M in, "
        f"${st.llm_price_output_per_m}/1M out): ${est:.4f}"
    )
    typer.echo(f"Actual spend: {'$0.00 (free tier)' if st.llm_free_tier else f'${est:.4f}'}")
    with session_scope(engine) as s:
        first = s.scalar(select(func.min(LLMUsageRow.created_at)))
        q = select(func.count()).select_from(AuditRecord).where(AuditRecord.model.is_not(None))
        if first is not None:
            q = q.where(AuditRecord.created_at < first)
        before = s.scalar(q) or 0
    if before:
        typer.echo(
            f"Before tracking started: {before} answer call(s) in the audit log, "
            "tokens not recorded."
        )


@app.command()
def serve(
    host: Annotated[str, typer.Option(help="Local only by default")] = "127.0.0.1",
    port: Annotated[int, typer.Option()] = 8000,
) -> None:
    """Run the HTTP API for the UI. Each /chat request can make a REAL LLM call."""
    import uvicorn

    uvicorn.run("ecourts_rag.api.app:app_from_env", factory=True, host=host, port=port)


@app.command()
def ask(
    question: str,
    case_id: Annotated[str | None, typer.Option(help="Single-case mode")] = None,
) -> None:
    """Answer a question with citations. Makes a REAL LLM call (uses your quota) unless the
    exact same request is already cached. CLAIM_CHECKER=llm_judge adds a second call."""
    st = get_settings()
    try:
        service = build_service(st, make_engine(st.database_url))
    except LLMError as e:
        raise typer.BadParameter(str(e)) from e
    answer = service.answer(question, filters=Filters(case_id=case_id))
    typer.echo(f"[{answer.status}] {answer.disclaimer}")
    if answer.refusal_reason:
        typer.echo(f"refusal reason: {answer.refusal_reason}")
    if answer.message:
        typer.echo(answer.message)
    for s in answer.sentences:
        typer.echo(f"- {s.text}  {' '.join(s.citations)}  ({s.support})")
    for c in answer.citations:
        typer.echo(f"  {c.chunk_id}: {c.case_title}, {c.court}, {c.decision_date}  {c.source_url}")
    for n in answer.notes:
        typer.echo(f"  note: {n}")
