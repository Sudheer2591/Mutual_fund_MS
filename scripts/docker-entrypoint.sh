#!/usr/bin/env bash
# Bootstrap vector index on first container start, then run the API.
set -euo pipefail

cd /app

if [ ! -f data/index/index_manifest.json ]; then
  echo "No vector index found — initializing knowledge base..."
  if compgen -G "data/processed/*.json" > /dev/null; then
    echo "Building index from processed chunks..."
    python ingestion/index_build.py --atomic || python ingestion/index_build.py --force
  else
    echo "Running first-time ingestion (may take several minutes)..."
    python ingestion/run_ingestion.py --force --with-index || true
  fi
fi

exec "$@"
