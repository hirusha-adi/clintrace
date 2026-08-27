from __future__ import annotations

from pathlib import Path

import typer
from alembic import command
from alembic.config import Config
from rich.console import Console
from rich.table import Table
from sqlalchemy import select, text

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.ingestion.dailymed import ingest_dailymed
from app.ingestion.fixtures import seed_fixtures
from app.ingestion.guidelines import ingest_guidelines
from app.ingestion.mesh import ingest_mesh
from app.ingestion.pubmed import ingest_pubmed_baseline, ingest_pubmed_updates
from app.ingestion.pmc import ingest_pmc
from app.ingestion.rxnorm import ingest_rxnorm
from app.ingestion.tga import ingest_tga
from app.ingestion.wikimed import WikiMedUnavailableError, ingest_wikimed
from app.models.entities import Source
from app.retrieval.service import RetrievalService
from app.services.embeddings import embed_pending_chunks
from app.services.indexing import build_opensearch_client, ping_opensearch, rebuild_index, validate_index

app = typer.Typer(no_args_is_help=True, help="ClinTrace medical evidence CLI")
db_app = typer.Typer(no_args_is_help=True)
source_app = typer.Typer(no_args_is_help=True)
ingest_app = typer.Typer(no_args_is_help=True)
seed_app = typer.Typer(no_args_is_help=True)
app.add_typer(db_app, name="db")
app.add_typer(source_app, name="source")
app.add_typer(ingest_app, name="ingest")
app.add_typer(seed_app, name="seed")
console = Console()


def _alembic_config() -> Config:
    backend_root = Path(__file__).resolve().parents[1]
    return Config(str(backend_root / "alembic.ini"))


@db_app.command("migrate")
def db_migrate() -> None:
    """Apply Alembic migrations."""
    command.upgrade(_alembic_config(), "head")
    console.print("[green]Database migrations applied.[/green]")


@source_app.command("list")
def source_list() -> None:
    with SessionLocal() as session:
        sources = session.scalars(select(Source).order_by(Source.authority_tier, Source.id)).all()
        table = Table("ID", "Name", "Tier", "Jurisdiction", "Enabled")
        for source in sources:
            table.add_row(source.id, source.name, str(source.authority_tier), source.jurisdiction, str(source.enabled))
        console.print(table)


@source_app.command("status")
def source_status() -> None:
    settings = get_settings()
    with SessionLocal() as session:
        from sqlalchemy import func

        from app.models.entities import Chunk, Document

        sources = session.scalars(select(Source).order_by(Source.authority_tier, Source.id)).all()
        table = Table("Source", "Documents", "Chunks", "Tier", "Enabled")
        for source in sources:
            docs = session.scalar(
                select(func.count()).select_from(Document).where(Document.source_id == source.id)
            ) or 0
            chunks = session.scalar(
                select(func.count())
                .select_from(Chunk)
                .join(Document, Chunk.document_id == Document.id)
                .where(Document.source_id == source.id)
            ) or 0
            table.add_row(
                source.id,
                str(docs),
                str(chunks),
                str(source.authority_tier),
                str(source.enabled),
            )
        console.print(table)
        console.print(f"OpenSearch: {'OK' if ping_opensearch() else 'UNAVAILABLE'}")
        console.print(f"Jurisdiction default: {settings.default_jurisdiction}")


@ingest_app.command("wikimed")
def ingest_wikimed_cmd(
    zim: Path = typer.Option(..., "--zim", help="Absolute path to WikiMed ZIM file"),
    batch_size: int = typer.Option(50, "--batch-size"),
    resume: bool = typer.Option(False, "--resume"),
    force: bool = typer.Option(False, "--force"),
    dry_run: bool = typer.Option(False, "--dry-run"),
    limit: int | None = typer.Option(None, "--limit"),
    skip_embeddings: bool = typer.Option(False, "--skip-embeddings"),
) -> None:
    try:
        with SessionLocal() as session:
            report = ingest_wikimed(
                zim,
                session=session,
                batch_size=batch_size,
                resume=resume,
                force=force,
                dry_run=dry_run,
                limit=limit,
                skip_embeddings=skip_embeddings,
            )
        console.print_json(data=report.to_dict())
    except WikiMedUnavailableError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc


@ingest_app.command("guidelines")
def ingest_guidelines_cmd(
    directory: Path = typer.Option(..., "--directory"),
    dry_run: bool = typer.Option(False, "--dry-run"),
) -> None:
    with SessionLocal() as session:
        report = ingest_guidelines(directory, session=session, dry_run=dry_run)
    console.print_json(data=report.to_dict())


@ingest_app.command("tga")
def ingest_tga_cmd(directory: Path = typer.Option(..., "--directory"), dry_run: bool = False) -> None:
    with SessionLocal() as session:
        report = ingest_tga(directory, session=session, dry_run=dry_run)
    console.print_json(data=report.to_dict())


@ingest_app.command("dailymed")
def ingest_dailymed_cmd(directory: Path = typer.Option(..., "--directory"), dry_run: bool = False) -> None:
    with SessionLocal() as session:
        report = ingest_dailymed(directory, session=session, dry_run=dry_run)
    console.print_json(data=report.to_dict())


@ingest_app.command("pubmed-baseline")
def ingest_pubmed_baseline_cmd(directory: Path = typer.Option(..., "--directory"), dry_run: bool = False) -> None:
    with SessionLocal() as session:
        report = ingest_pubmed_baseline(directory, session=session, dry_run=dry_run)
    console.print_json(data=report.to_dict())


@ingest_app.command("pubmed-updates")
def ingest_pubmed_updates_cmd(directory: Path = typer.Option(..., "--directory"), dry_run: bool = False) -> None:
    with SessionLocal() as session:
        report = ingest_pubmed_updates(directory, session=session, dry_run=dry_run)
    console.print_json(data=report.to_dict())


@ingest_app.command("pmc")
def ingest_pmc_cmd(directory: Path = typer.Option(..., "--directory"), dry_run: bool = False) -> None:
    with SessionLocal() as session:
        report = ingest_pmc(directory, session=session, dry_run=dry_run)
    console.print_json(data=report.to_dict())


@ingest_app.command("rxnorm")
def ingest_rxnorm_cmd(directory: Path = typer.Option(..., "--directory"), dry_run: bool = False) -> None:
    with SessionLocal() as session:
        report = ingest_rxnorm(directory, session=session, dry_run=dry_run)
    console.print_json(data=report.to_dict())


@ingest_app.command("mesh")
def ingest_mesh_cmd(directory: Path = typer.Option(..., "--directory"), dry_run: bool = False) -> None:
    with SessionLocal() as session:
        report = ingest_mesh(directory, session=session, dry_run=dry_run)
    console.print_json(data=report.to_dict())


@app.command("embed")
def embed_cmd(limit: int | None = typer.Option(None, "--limit")) -> None:
    with SessionLocal() as session:
        result = embed_pending_chunks(session, limit=limit)
    console.print_json(data=result)


@app.command("index")
def index_group() -> None:
    console.print("Use: medrag index rebuild | medrag index validate")


index_app = typer.Typer(no_args_is_help=True)
app.add_typer(index_app, name="index")


@index_app.command("rebuild")
def index_rebuild() -> None:
    with SessionLocal() as session:
        client = build_opensearch_client()
        result = rebuild_index(session, client)
    console.print_json(data=result)


@index_app.command("validate")
def index_validate() -> None:
    result = validate_index()
    console.print_json(data=result)


@app.command("retrieve")
def retrieve_cmd(
    query: str = typer.Option(..., "--query", "-q"),
    jurisdiction: str = typer.Option("AU", "--jurisdiction", "-j"),
    max_results: int = typer.Option(10, "--max-results"),
) -> None:
    service = RetrievalService()
    results = service.retrieve(query, jurisdiction=jurisdiction, max_results=max_results)
    console.print_json(data=results.model_dump(mode="json"))


@app.command("query")
def query_cmd(
    query: str = typer.Option(..., "--query", "-q"),
    jurisdiction: str = typer.Option("AU", "--jurisdiction", "-j"),
    retrieval_only: bool = typer.Option(True, "--retrieval-only/--generate"),
) -> None:
    from app.schemas.query import QueryRequest
    from app.services.query_service import QueryService

    with SessionLocal() as session:
        req = QueryRequest(query=query, jurisdiction=jurisdiction, synthesize=not retrieval_only)
        response = QueryService().query(req, db=session)
    console.print_json(data=response.model_dump(mode="json"))


@app.command("mcp")
def mcp_cmd(transport: str = typer.Option("stdio", "--transport")) -> None:
    from app.mcp.server import run_mcp

    run_mcp(transport=transport)


@app.command("evaluate")
def evaluate_cmd(
    dataset: Path = typer.Option(None, "--dataset"),
) -> None:
    from app.core.config import REPO_ROOT
    from app.services.evaluation import run_evaluation

    dataset_path = dataset or (REPO_ROOT / "evaluation" / "datasets" / "smoke.yaml")
    with SessionLocal() as session:
        result = run_evaluation(session, dataset_path=dataset_path)
    console.print_json(data=result)


@app.command("doctor")
def doctor_cmd() -> None:
    settings = get_settings()
    checks: list[tuple[str, bool, str]] = []

    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
        checks.append(("PostgreSQL", True, settings.database_url))
    except Exception as exc:
        checks.append(("PostgreSQL", False, str(exc)))

    os_ok = ping_opensearch()
    checks.append(("OpenSearch", os_ok, settings.opensearch_url))

    for directory in [settings.data_dir, settings.raw_dir, settings.normalized_dir, settings.fixtures_dir]:
        checks.append((f"Directory {directory.name}", directory.exists(), str(directory.resolve())))

    try:
        import mcp  # noqa: F401

        checks.append(("MCP SDK", True, "installed"))
    except ImportError:
        checks.append(("MCP SDK", False, "pip/uv install mcp"))

    try:
        from sentence_transformers import SentenceTransformer  # noqa: F401

        checks.append(("Embedding model package", True, settings.embedding_model))
    except ImportError:
        checks.append(("Embedding model package", False, "sentence-transformers missing"))

    table = Table("Check", "Status", "Details")
    for name, ok, detail in checks:
        table.add_row(name, "[green]OK[/green]" if ok else "[red]FAIL[/red]", detail)
    console.print(table)


@seed_app.command("fixtures")
def seed_fixtures_cmd(
    fixtures_dir: Path | None = typer.Option(None, "--fixtures-dir"),
    no_index: bool = typer.Option(False, "--no-index"),
) -> None:
    with SessionLocal() as session:
        report = seed_fixtures(session, fixtures_dir=fixtures_dir, rebuild_search_index=not no_index)
    console.print_json(data=report.to_dict())


if __name__ == "__main__":
    app()
