"""Phase 8 deployment artifact checks."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_dockerfile_exists() -> None:
    assert (PROJECT_ROOT / "Dockerfile").is_file()


def test_docker_compose_exists() -> None:
    assert (PROJECT_ROOT / "docker-compose.yml").is_file()


def test_docker_entrypoint_exists() -> None:
    entrypoint = PROJECT_ROOT / "scripts" / "docker-entrypoint.sh"
    assert entrypoint.is_file()
    assert entrypoint.read_text(encoding="utf-8").startswith("#!/usr/bin/env bash")


def test_readme_has_required_sections() -> None:
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    required = (
        "## Prerequisites",
        "## Environment variables",
        "## First-time ingestion",
        "## Starting the API and UI",
        "## Daily scheduler",
        "## Selected AMC and corpus",
        "## Architecture",
        "## Known limitations",
        "## Disclaimer",
        "Facts-only. No investment advice.",
    )
    for section in required:
        assert section in readme
