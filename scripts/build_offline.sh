#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

# Compose validates env_file even during image builds; use safe placeholders if absent.
CREATED_ENV=0
if [[ ! -f .env ]]; then
  cp .env.example .env
  CREATED_ENV=1
fi
cleanup() {
  if [[ "$CREATED_ENV" -eq 1 ]]; then rm -f .env; fi
}
trap cleanup EXIT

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
