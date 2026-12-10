# Lichina

[English](README.md) | [Русский](README.ru.md)

**Reversible pseudonymization gateway for external LLMs.**
Your prompts leave the building without the data.

```
your app ──▶ Lichina :8787 ──▶ OpenAI-compatible upstream
                                  OpenAI · DeepSeek · OpenRouter · vLLM · Ollama
              │
              ├─ detects RU PII (ИНН, СНИЛС, ОГРН, карты, паспорт, ФИО, адреса)
              ├─ replaces values with stable surrogates: PER_7K2M9QAT
              ├─ keeps the mapping in an encrypted vault (AES-256-GCM)
              └─ restores originals in the answer, including SSE streams
```

## Why

Blocking ChatGPT does not work: people route around it. Encryption does not work
either — a model cannot reason about ciphertext. What works is *pseudonymization*:
the model sees `PER_7K2M9QAT` and `INN_DF2EZHQU`, understands the shape of the
data, answers normally, and you substitute the real values back on the way out.

The model's answer quality stays the same because the surrogates preserve the
entity type. The vault never leaves your infrastructure.

Lichina speaks the **OpenAI chat format**, so anything OpenAI-compatible works by
changing the base URL: OpenAI, DeepSeek, OpenRouter, vLLM, Ollama.

Anthropic's native `/v1/messages` API is *not* OpenAI-compatible — different schema,
different stream events — and is not proxied today. Reach Claude through OpenRouter,
which normalises it, or add a translation adapter (not written yet, and we would
rather say so than imply support that does not exist).

## Quick start

```bash
pip install -e ".[dev]"

export LICHINA_KEY="$(python -m lichina keygen)"
export LICHINA_AUTH="dev-token=demo"                    # token=dossier
export LICHINA_UPSTREAM_URL="https://api.openai.com/v1"
export LICHINA_UPSTREAM_KEY="sk-..."

python -m lichina serve --port 8787
```

Point any OpenAI-compatible client at `http://127.0.0.1:8787/v1`:

```bash
curl http://127.0.0.1:8787/v1/chat/completions \
  -H "Authorization: Bearer dev-token" \
  -H "Content-Type: application/json" \
  -d '{"model":"gpt-4o-mini","messages":[
        {"role":"user","content":"Клиент Петров Иван Сергеевич, ИНН 7707083893. Предложи апсейл."}]}'
```

What the upstream sees:

```json
{"role":"user","content":"Клиент PER_7K2M9QAT, ИНН INN_DF2EZHQU. Предложи апсейл."}
```

What you get back: the original name and ИНН, restored.

### Docker

```bash
export LICHINA_KEY="$(python3 -c 'import base64,os;print(base64.b64encode(os.urandom(32)).decode())')"
docker compose up --build
bash scripts/smoke.sh     # end-to-end check
```

## Browser extension

`extension/` is an unpacked MV3 extension for manual mode: paste, mask, copy, and
restore the answer. It talks to `/api/mask` and `/api/restore` on your local gateway.

It deliberately does **not** intercept web chats: those endpoints are proprietary and
their streaming protocols break on every UI release. A tool you invoke beats a
man-in-the-middle that silently stops working.

## Kubernetes

```bash
helm install lichina deploy/helm/lichina \
  --set vault.dsn="postgresql://user:pass@pg:5432/lichina" \
  --set replicaCount=2 \
  --set admin.token="$(openssl rand -hex 16)"
```

The chart refuses to render more than one replica without `vault.dsn`: SQLite cannot
be shared, and a silent two-replica setup would corrupt surrogate consistency. Without
a DSN you get one replica on an emptyDir — a demo, not a deployment.

## MCP server

For agents that cannot be pointed at a base URL, there is a stdio MCP server:

```json
{
  "mcpServers": {
    "lichina": {
      "command": "lichina-mcp",
      "env": {
        "LICHINA_KEY": "<base64 key>",
        "LICHINA_DB": "~/.lichina/mcp.db"
      }
    }
  }
}
```

| Tool | What it does |
|---|---|
| `mask` | replace PII with surrogates; returns masked text and entity counts |
| `restore` | bring back original values for the same dossier |
| `inspect` | show kinds and counts without changing the text |

**Honest limitation:** unlike the proxy, the calling agent still sees the plaintext
before it calls `mask`. MCP is a primitive, not a guarantee — use the proxy when you
control the HTTP path, and MCP when you only control tool calls.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `LICHINA_KEY` | — (required) | base64 of 32 bytes; encrypts the vault and derives tokens |
| `LICHINA_AUTH` | — (required) | `token=dossier,token2=dossier2` |
| `LICHINA_UPSTREAM_URL` | `https://api.openai.com/v1` | provider base URL |
| `LICHINA_UPSTREAM_KEY` | — | key sent upstream |
| `LICHINA_DB` | `.lichina/vault.db` | SQLite path or Postgres DSN |
| `LICHINA_TTL` | `604800` | vault entry lifetime, seconds (`0` = forever) |
| `LICHINA_MAX_HOLD` | `24` | chars held back while streaming |
| `LICHINA_DICT` | — | custom terms, `|`-separated |
| `LICHINA_NER` | `false` | enable the optional Natasha adapter |
| `LICHINA_POLICY` | — | path to `policy.yaml` (blocks, masking, scope) |
| `LICHINA_CAPTURE` | — | JSONL path for masked samples (evaluation, `0600`) |
| `LICHINA_OLD_KEYS` | — | comma-separated previous keys, decryption only |
| `LICHINA_TOKEN_KEY` | = `LICHINA_KEY` | separate key for surrogate derivation (keeps tokens stable across rotation) |
| `LICHINA_ADMIN_TOKEN` | — | enables `DELETE /admin/dossiers/{id}` (right to erasure) |
| `LICHINA_PURGE_INTERVAL` | `3600` | TTL purge period, seconds |

### Postgres (multi-instance)

```bash
pip install "lichina[postgres]"
export LICHINA_DB="postgresql://user:pass@host:5432/lichina"
```

One table and one index, created on first start. Reads and writes are batched: a request
with 20 entities costs one `INSERT` and one `SELECT`, not 40 round trips. Vault calls run
in a worker thread, so a slow database does not stall the event loop.

SQLite stays the default: a single process, zero infrastructure.

```bash
docker compose -f docker-compose.yml -f docker-compose.postgres.yml up --build
```

### Metrics

`GET /metrics` exposes Prometheus text format: requests by endpoint/dossier/status,
entities by kind, policy blocks, and duration sums. Labels never carry values.
No client library — a few counters under a lock.

### Policy

```yaml
# policy.yaml
default:
  mode: token          # token | mask
  deny: [PSP]          # request is rejected with 422, nothing is sent upstream
  only: []             # if non-empty, only these kinds are masked irreversibly
dossiers:
  analytics:
    mode: mask         # this dossier never gets values back
```

The file is watched: changes apply within 5 seconds, no restart. The file stays the
source of truth — it is reviewed in a pull request, not edited through an API, so
configuration cannot drift away from what was approved.

`deny` is a hard stop: the request never reaches the provider and the vault is not
touched. `mode: mask` replaces values with `CRD_████████` — unrecoverable, for
analytics and training pipelines. The default `token` mode keeps the round trip.

### Key rotation

```bash
export LICHINA_KEY="$(python -m lichina keygen)"      # new key
export LICHINA_OLD_KEYS="<previous key>"              # decrypt-only
export LICHINA_TOKEN_KEY="<stable token key>"         # optional, keeps surrogates stable
```

Records written with the old key keep decrypting; everything new is encrypted with the
current one. Drop `LICHINA_OLD_KEYS` after the TTL has expired — that is the moment the
old key is genuinely worthless.

### Endpoints

| Method | Path | What |
|---|---|---|
| POST | `/v1/chat/completions` | chat, streaming and tool calls supported |
| POST | `/v1/responses` | Responses API, streaming included |
| POST | `/v1/embeddings` | text is tokenized before leaving; vectors pass through |
| POST | `/api/mask` | mask a string without calling a model |
| POST | `/api/restore` | restore surrogates in a string |
| GET | `/v1/models` | passthrough to the provider |
| GET | `/admin/policies` | effective policy (default + dossiers) |
| POST | `/admin/reload` | re-read the policy file now |
| DELETE | `/admin/dossiers/{id}` | drop every mapping of a dossier |
| GET | `/healthz` | liveness |

Retention is enforced, not decorative: expired vault entries are purged in the
background every `LICHINA_PURGE_INTERVAL`, and a dossier can be deleted on demand.

### Request headers

| Header | Effect |
|---|---|
| `Authorization: Bearer <token>` | required; binds the request to a dossier |
| `X-Dossier-Id` | optional; must match the token's dossier, otherwise 403 |
| `X-Reidentify-Response: false` | **proof mode** — return the answer with surrogates, unmodified |

Proof mode is the audit story: ask the model to repeat your question, disable
re-identification, and show the raw answer. That is exactly what left the network.

## What it detects

Deterministic detectors (no ML, no network):

| Kind | Examples | Rule |
|---|---|---|
| `INN` | 10/12 digits | checksum, or an explicit `ИНН` label |
| `SNL` | `112-233-445 95` | checksum |
| `OGR` | 13/15 digits | checksum, or label |
| `KPP` / `BIK` / `ACC` / `ZIP` | — | require a nearby label |
| `CRD` | 16 digits, grouped or bare | Luhn |
| `PSP` | `45 10 № 123456` | shape |
| `TEL` / `EML` | — | shape |
| `ADR` | `г. Москва, ул. Лесная, д. 1` | marker chain |
| `PER` | `Петров Иван Сергеевич` | requires a patronymic |
| `SEC` | your terms | `LICHINA_DICT` |

On the **synthetic** corpus (286 entities) rules score 1.000 / 1.000 — but that
corpus is written by the same hand as the rules, so read it as a regression test,
not as quality.

On an **external** dataset ([alrosait/pii-synthetic-ru], 4 500 rows, MIT) the same
pipeline scores:

| mode | metric | recall | precision |
|---|---|---:|---:|
| rules | exact | 0.480 | 0.850 |
| rules | overlap (IoU ≥ 0.5) | 0.553 | 0.980 |
| rules + NER | exact | 0.768 | 0.816 |
| rules + NER | overlap | 0.863 | 0.918 |

Addresses went from 0.064 to 0.777 recall (overlap) after the address detector was
rewritten as a marker chain instead of one template. Names reach 0.942 with NER.
Full numbers, methodology and a dataset catalogue: [docs/benchmarks.md](docs/benchmarks.md).

[alrosait/pii-synthetic-ru]: https://huggingface.co/datasets/alrosait/pii-synthetic-ru

## NER (optional)

Rules only see what has a shape. Bare surnames and organisations have none, so
there is an opt-in adapter on top of [Natasha](https://github.com/natasha/natasha):

```bash
pip install "lichina[ner]"
export LICHINA_NER=true
```

What it adds, measured on the `hard` subset of the corpus (39 entities: surnames,
two-word names, organisations with a legal form, plus negative controls):

| | recall | precision |
|---|---:|---:|
| rules only | 0.000 | 1.000 |
| rules + NER | 1.000 | 1.000 |

The cost is real: **p50 2.1 ms → 37.5 ms, p95 2.3 ms → 45.4 ms** on a 2 KB prompt,
about 200 MB of models, and a cold start on first use. That is why it is off by
default and why the models are an extra, not a hard dependency.

Filters keep precision honest — NER happily tags `ОУФМС` as an organisation or
`Иван-чай` as a person, so ORG requires a legal form or quotes, address words are
rejected, all-caps abbreviations are rejected, and hyphenated common nouns are not
people.

## Design decisions

- **Deterministic surrogates.** `HMAC(key, dossier|kind|value)` → the same person
  keeps the same token inside a dossier, different dossiers never collide.
  No plaintext lookup on the forward path.
- **Vault scoped by dossier.** Deleting a dossier deletes its mapping; no
  correlation across unrelated tasks.
- **AES-256-GCM with dossier-bound AAD.** A ciphertext copied into another
  dossier will not decrypt.
- **Streaming safe by construction.** The restorer holds back the tail and cuts
  only at non-word boundaries; surrogates are whole words, so a half token can
  never reach the client.
- **Metadata-only audit.** Entity types and counts, never values.

## Evaluating on real traffic

Synthetic corpora prove the rules work; they say nothing about what a given
organisation leaks. The procedure is in [docs/real-traffic.md](docs/real-traffic.md):

```bash
export LICHINA_CAPTURE=/var/lib/lichina/samples.jsonl   # masked samples only
lichina review /var/lib/lichina/samples.jsonl          # human labels -> leak rate
```

The sample file contains the masked text — the same thing the provider saw — with
`0600` permissions. A reviewer answers one question per sample: is anything still
identifiable? That leak rate is the honest recall number, and every leak found
becomes a regression case in the corpus.

## What the proxy guarantees — and what it does not

It is a control, not a guarantee. Being precise about the difference is the whole
point of a security component.

**Holds:**

- every string in the body of `/v1/chat/completions`, `/v1/responses` and
  `/v1/embeddings` is inspected and replaced before the request leaves the process —
  tests assert the captured upstream body contains none of the corpus values;
- unknown paths return `404` instead of being forwarded: a catch-all proxy would be
  convenient and would silently leak un-tokenized payloads;
- the vault is encrypted and dossier-scoped, so a stolen database does not yield the
  mapping without the key.

**Does not hold:**

- it cannot stop someone from going around it — a phone, another tool, a personal
  account. This is a chokepoint only where traffic actually passes through it;
- it does not parse images, audio or PDFs. A scanned passport attached as a picture is
  not tokenized;
- it masks only what the detectors see: a bare surname or an unnamed entity gets through;
- a model can still infer a value from context (quasi-identifiers) even when the
  explicit identifier was replaced.

## Limitations

- Bare surnames with no patronymic are not detected (precision over recall).
- A surrogate mangled by more than one character is not restored.
- Only `/v1/chat/completions` (plus `/v1/models` passthrough) is proxied today.
- Single-node SQLite vault; no HA, no multi-tenant admin.
- An open-source component, not a certified product: no ФСТЭК/КС3 claims, no ГОСТ TLS,
  and certification is explicitly out of scope. If you need a certified package, this is
  a component to build one around, not the package itself.

## Roadmap

1. ~~NER adapter behind a flag~~ — done, see `.specify/specs/002-ner`. Next: an eval
   set from real (anonymized) traffic, because the current corpus is synthetic and
   the filters were tuned on it.
2. Embeddings and responses endpoints.
3. Postgres vault, TTL jobs, key rotation.
4. Admin UI: policies per role, dictionaries, audit dashboard.
5. Images/OCR, and a browser extension for chat UIs.

## Development

```bash
pre-commit install        # once: lint and format before every commit
python scripts/gen_corpus.py
pytest -q
python scripts/eval_corpus.py
ruff check . && ruff format --check . && mypy src
```

Process artifacts live in `.specify/` — constitution, spec, plan, tasks.
The repo is built spec-first; every acceptance criterion maps to a test.

## License

MIT.
