# Lichina

[English](README.md) | [Русский](README.ru.md)

**Reversible pseudonymization gateway for external LLMs.**
Your prompts leave the building without the data.

```
your app ──▶ Lichina :8787 ──▶ OpenAI / Anthropic / OpenRouter / DeepSeek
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

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `LICHINA_KEY` | — (required) | base64 of 32 bytes; encrypts the vault and derives tokens |
| `LICHINA_AUTH` | — (required) | `token=dossier,token2=dossier2` |
| `LICHINA_UPSTREAM_URL` | `https://api.openai.com/v1` | provider base URL |
| `LICHINA_UPSTREAM_KEY` | — | key sent upstream |
| `LICHINA_DB` | `.lichina/vault.db` | SQLite vault path |
| `LICHINA_TTL` | `604800` | vault entry lifetime, seconds (`0` = forever) |
| `LICHINA_MAX_HOLD` | `24` | chars held back while streaming |
| `LICHINA_DICT` | — | custom terms, `|`-separated |
| `LICHINA_NER` | `false` | enable the optional Natasha adapter |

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
| `ADR` | `г. Москва, ул. Лесная, д. 1` | shape |
| `PER` | `Петров Иван Сергеевич` | requires a patronymic |
| `SEC` | your terms | `LICHINA_DICT` |

On the **synthetic** corpus (286 entities) rules score 1.000 / 1.000 — but that
corpus is written by the same hand as the rules, so read it as a regression test,
not as quality.

On an **external** dataset ([alrosait/pii-synthetic-ru], 4 500 rows, MIT) the same
pipeline scores:

| mode | recall | precision |
|---|---:|---:|
| rules | 0.208 | 0.931 |
| rules + NER | 0.490 | 0.771 |

Names: 0.338 → 0.889 recall with NER. Addresses: 0.064 — the address detector needs
a rewrite. Full numbers, methodology and a dataset catalogue:
[docs/benchmarks.md](docs/benchmarks.md).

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

## Limitations

- Bare surnames with no patronymic are not detected (precision over recall).
- A surrogate mangled by more than one character is not restored.
- Only `/v1/chat/completions` (plus `/v1/models` passthrough) is proxied today.
- Single-node SQLite vault; no HA, no multi-tenant admin.
- Not a certified product: no ФСТЭК/КС3 claims, no ГОСТ TLS.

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
python scripts/gen_corpus.py
pytest -q
python scripts/eval_corpus.py
ruff check . && ruff format --check . && mypy src
```

Process artifacts live in `.specify/` — constitution, spec, plan, tasks.
The repo is built spec-first; every acceptance criterion maps to a test.

## License

MIT.
