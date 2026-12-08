#!/usr/bin/env bash
# End-to-end check against docker compose.
set -euo pipefail

cd "$(dirname "$0")/.."
export LICHINA_KEY="${LICHINA_KEY:-$(python3 -c 'import base64,os;print(base64.b64encode(os.urandom(32)).decode())')}"

cleanup() { docker compose down -v --remove-orphans >/dev/null 2>&1 || true; }
trap cleanup EXIT

docker compose up -d --build
for _ in $(seq 1 40); do
  if curl -fsS http://127.0.0.1:8787/healthz >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -fsS http://127.0.0.1:8787/healthz

RESP=$(curl -fsS http://127.0.0.1:8787/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer demo-token' \
  -d '{"model":"m","messages":[{"role":"user","content":"Клиент Петров Иван Сергеевич, ИНН 7707083893"}]}')

echo "$RESP"
echo "$RESP" | grep -q "Петров Иван Сергеевич" || { echo "FAIL: value not restored"; exit 1; }
echo "$RESP" | grep -q "7707083893" || { echo "FAIL: INN not restored"; exit 1; }
echo "SMOKE PASS"
