#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

docker compose build
mkdir -p dist
docker save pid-api pid-web -o dist/pid-platform-images.tar

SIZE="$(du -h dist/pid-platform-images.tar | cut -f1)"
echo "Offline image bundle: dist/pid-platform-images.tar ($SIZE)"
cat <<'EOF'

On the customer server (copy this repository and the tar file; create .env first):
  cp .env.example .env && mkdir -p data
  docker load -i dist/pid-platform-images.tar
  docker compose up -d

EOF
