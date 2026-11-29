"""Command line: `rag db-upgrade`, `rag etl`, `rag search`."""

import json
from pathlib import Path
from typing import Annotated

import typer

from ecourts_rag.config import get_settings
from ecourts_rag.etl.embedder import get_embedder
from ecourts_rag.etl.pipeline import run_etl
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
        typer.echo(f"        {r.text_en[:160].replace(chr(10), ' ')}")
