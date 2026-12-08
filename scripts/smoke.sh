#!/usr/bin/env bash
# End-to-end check against docker compose.
set -euo pipefail

cd "$(dirname "$0")/.."
export LICHINA_KEY="${LICHINA_KEY:-$(python3 -c 'import base64,os;print(base64.b64encode(os.urandom(32)).decode())')}"
export LICHINA_PORT="${LICHINA_PORT:-18787}"
BASE="http://127.0.0.1:${LICHINA_PORT}"

cleanup() { docker compose down -v --remove-orphans >/dev/null 2>&1 || true; }
trap cleanup EXIT

docker compose up -d --build
for _ in $(seq 1 40); do
  if curl -fsS "$BASE/healthz" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -fsS "$BASE/healthz"

RESP=$(curl -fsS "$BASE/v1/chat/completions" \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer demo-token' \
  -d '{"model":"m","messages":[{"role":"user","content":"Клиент Петров Иван Сергеевич, ИНН 7707083893"}]}')

echo "$RESP"
echo "$RESP" | grep -q "Петров Иван Сергеевич" || { echo "FAIL: value not restored"; exit 1; }
echo "$RESP" | grep -q "7707083893" || { echo "FAIL: INN not restored"; exit 1; }

# Proof mode: what the upstream actually received.
PROOF=$(curl -fsS "$BASE/v1/chat/completions" \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer demo-token' \
  -H 'X-Reidentify-Response: false' \
  -d '{"model":"m","messages":[{"role":"user","content":"Клиент Петров Иван Сергеевич, ИНН 7707083893"}]}')

echo "$PROOF"
echo "$PROOF" | grep -q "PER_" || { echo "FAIL: surrogate not sent upstream"; exit 1; }
if echo "$PROOF" | grep -q "Петров Иван Сергеевич"; then
  echo "FAIL: plaintext name reached upstream"; exit 1
fi
echo "SMOKE PASS"
