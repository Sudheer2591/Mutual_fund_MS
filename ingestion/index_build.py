"""Build and persist the ChromaDB vector index from processed chunks."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import chromadb

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import Settings, get_settings
from app.embeddings import embed_texts
from ingestion.chunk import load_all_processed_chunks
from ingestion.models import Chunk

MANIFEST_FILENAME = "index_manifest.json"


def chunk_id(chunk: Chunk) -> str:
    """Stable unique ID for a chunk in the vector store."""
    return f"{chunk.doc_id}::{chunk.chunk_index}"


def embedding_document(chunk: Chunk) -> str:
    """Text used for embedding — section context prepended for retrieval clarity."""
    return (
        f"Section: {chunk.section} | Scheme: {chunk.scheme_name}\n"
        f"{chunk.content}"
    )


def chunk_metadata(chunk: Chunk) -> dict[str, str | int | float | bool]:
    """Chroma-compatible metadata for filtering and citation."""
    return {
        "doc_id": chunk.doc_id,
        "source_url": chunk.source_url,
        "scheme_name": chunk.scheme_name,
        "amc": chunk.amc,
        "category": chunk.category,
        "sub_category": chunk.sub_category,
        "section": chunk.section,
        "last_updated": chunk.last_updated,
        "chunk_index": chunk.chunk_index,
    }


def metadata_to_chunk(metadata: dict[str, Any], content: str) -> Chunk:
    """Reconstruct a Chunk from stored vector metadata."""
    return Chunk(
        doc_id=str(metadata["doc_id"]),
        source_url=str(metadata["source_url"]),
        scheme_name=str(metadata["scheme_name"]),
        amc=str(metadata["amc"]),
        category=str(metadata["category"]),
        sub_category=str(metadata["sub_category"]),
        section=metadata["section"],  # type: ignore[arg-type]
        content=content,
        last_updated=str(metadata["last_updated"]),
        chunk_index=int(metadata["chunk_index"]),
    )


def sort_chunks(chunks: list[Chunk]) -> list[Chunk]:
    """Sort chunks deterministically before indexing."""
    return sorted(chunks, key=lambda item: (item.doc_id, item.chunk_index))


def get_chroma_client(index_dir: Path) -> chromadb.PersistentClient:
    index_dir.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(index_dir))


def reset_collection(client: chromadb.PersistentClient, collection_name: str) -> None:
    """Delete an existing collection so rebuilds are deterministic."""
    try:
        client.delete_collection(collection_name)
    except Exception:
        pass


def _clear_index_dir(index_dir: Path) -> None:
    """Remove all contents of an index directory except .gitkeep."""
    if not index_dir.exists():
        return
    for child in index_dir.iterdir():
        if child.name == ".gitkeep":
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def build_index(
    settings: Settings | None = None,
    *,
    force: bool = False,
    target_dir: Path | None = None,
) -> dict[str, Any]:
    """Embed processed chunks and persist to ChromaDB."""
    settings = settings or get_settings()
    settings.ensure_data_directories()

    chunks = sort_chunks(load_all_processed_chunks(settings.processed_data_dir))
    if not chunks:
        raise FileNotFoundError(
            f"No processed chunks found in {settings.processed_data_dir}. "
            "Run ingestion first: python ingestion/run_ingestion.py"
        )

    index_dir = target_dir or settings.index_data_dir
    if force:
        _clear_index_dir(index_dir)

    client = get_chroma_client(index_dir)
    if force:
        reset_collection(client, settings.chroma_collection_name)

    collection = client.get_or_create_collection(
        name=settings.chroma_collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    existing_ids: set[str] = set()
    if collection.count() > 0:
        batch_size = 500
        offset = 0
        while offset < collection.count():
            batch = collection.get(
                limit=batch_size,
                offset=offset,
                include=[],
            )
            existing_ids.update(batch.get("ids", []))
            offset += batch_size

    ids = [chunk_id(chunk) for chunk in chunks]
    documents = [embedding_document(chunk) for chunk in chunks]
    metadatas = [chunk_metadata(chunk) for chunk in chunks]
    embeddings = embed_texts(documents, settings.sentence_transformer_model)

    new_ids: list[str] = []
    new_documents: list[str] = []
    new_metadatas: list[dict[str, str | int | float | bool]] = []
    new_embeddings: list[list[float]] = []

    for idx, chunk_key in enumerate(ids):
        if chunk_key not in existing_ids:
            new_ids.append(chunk_key)
            new_documents.append(documents[idx])
            new_metadatas.append(metadatas[idx])
            new_embeddings.append(embeddings[idx])

    if new_ids:
        collection.add(
            ids=new_ids,
            documents=new_documents,
            metadatas=new_metadatas,
            embeddings=new_embeddings,
        )

    manifest = {
        "built_at": datetime.now(timezone.utc).isoformat(),
        "embedding_model": settings.sentence_transformer_model,
        "collection_name": settings.chroma_collection_name,
        "chunk_count": len(chunks),
        "indexed_ids": len(ids),
        "newly_added": len(new_ids),
        "force_rebuild": force,
        "index_path": str(index_dir),
    }
    manifest_path = index_dir / MANIFEST_FILENAME
    with manifest_path.open("w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, ensure_ascii=False)

    return manifest


def atomic_swap_index(settings: Settings | None = None) -> None:
    """Atomically promote staging index to live; retain previous on failure."""
    settings = settings or get_settings()
    staging = settings.index_staging_dir
    live = settings.index_data_dir
    previous = settings.index_previous_dir

    manifest_path = staging / MANIFEST_FILENAME
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"Staging index manifest not found: {manifest_path}. "
            "Build to staging before swapping."
        )

    if previous.exists():
        shutil.rmtree(previous)

    has_live_index = live.exists() and any(
        child.name != ".gitkeep" for child in live.iterdir()
    )
    if has_live_index:
        shutil.move(str(live), str(previous))
    elif live.exists():
        shutil.rmtree(live)

    live.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(staging), str(live))
    settings.index_staging_dir.mkdir(parents=True, exist_ok=True)


def build_index_atomic(settings: Settings | None = None) -> dict[str, Any]:
    """Build index in staging, validate, then atomically swap to live."""
    settings = settings or get_settings()
    settings.ensure_data_directories()
    staging = settings.index_staging_dir

    if staging.exists():
        _clear_index_dir(staging)
    staging.mkdir(parents=True, exist_ok=True)

    try:
        manifest = build_index(settings, force=True, target_dir=staging)
        if manifest.get("chunk_count", 0) <= 0:
            raise ValueError("Index build produced zero chunks")
        atomic_swap_index(settings)
        manifest["atomic_swap"] = True
        manifest["index_path"] = str(settings.index_data_dir)
        _notify_index_reloaded()
        return manifest
    except Exception:
        if staging.exists():
            _clear_index_dir(staging)
        raise


def _notify_index_reloaded() -> None:
    """Invalidate cached retriever/RAG clients after an index swap."""
    try:
        from app.retrieval import invalidate_retriever_caches
        from app.rag import invalidate_rag_pipeline_cache

        invalidate_retriever_caches()
        invalidate_rag_pipeline_cache()
    except ImportError:
        pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build vector index from processed chunks")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Delete and rebuild the ChromaDB collection from scratch",
    )
    parser.add_argument(
        "--atomic",
        action="store_true",
        help="Build in staging and atomically swap to live index (zero-downtime)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.atomic:
        manifest = build_index_atomic()
    else:
        manifest = build_index(force=args.force)
    print(
        f"Index build complete: {manifest['chunk_count']} chunks, "
        f"{manifest['newly_added']} newly added."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
