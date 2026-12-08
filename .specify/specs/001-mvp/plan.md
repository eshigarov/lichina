# План 001 — MVP

Стек: Python 3.12+, FastAPI, httpx, pydantic v2, cryptography (AES-GCM), SQLite (stdlib) для vault,
pytest, ruff, mypy, Docker.

## Структура

```
src/lichina/
  __main__.py          # uvicorn entrypoint, CLI: serve / eval / bench
  config.py            # env + YAML-конфиг, валидация
  models.py            # pydantic-модели OpenAI chat + внутренние
  app.py               # FastAPI: /v1/chat/completions, /healthz, /v1/models
  proxy.py             # оркестрация: detect → tokenize → upstream → detokenize
  streaming.py         # SSE-парсер, буферизация, безопасная детокенизация
  detectors/
    base.py            # Finding, Detector Protocol, Pipeline
    checksums.py       # Луна, контрольные суммы ИНН/СНИЛС/ОГРН
    regex_ru.py        # паспорт, телефон, email, карта, ИНН, СНИЛС, ОГРН, КПП, БИК, р/с, индекс
    names.py           # эвристика ФИО (словарь имён + отчества + контекст)
    dictionary.py      # пользовательские термины из config
    ner.py             # опциональный адаптер (Natasha), выключен по умолчанию
  tokenizer.py         # генерация суррогатов, консистентность, режимы
  vault.py             # SQLite + AES-GCM, скоуп по досье, TTL
  crypto.py            # обёртка AES-256-GCM, ключ из env
  detokenize.py        # восстановление, fuzzy, регистр, границы слова
  postprocess.py       # пробелы/падежи/пунктуация после подстановки
  audit.py             # структурный лог без значений
tests/                 # unit + golden corpus + e2e + redteam + bench-порог
scripts/eval_corpus.py # метрики recall/precision по корпусу
scripts/bench.py       # замер оверхеда
```

## Критерий → файл → проверка

| AC | Файлы | Проверка |
|---|---|---|
| AC1 | `proxy.py`, `tokenizer.py` | `tests/test_no_plaintext_upstream.py` |
| AC2 | `detokenize.py` | `tests/test_roundtrip.py` |
| AC3 | `streaming.py` | `tests/test_streaming.py` (сплит токена, обрыв, tool_calls) |
| AC4 | `detectors/*` | `scripts/eval_corpus.py` + `tests/test_corpus_recall.py` |
| AC5 | `vault.py`, `tokenizer.py` | `tests/test_vault.py` |
| AC6 | `app.py`, `proxy.py` | `tests/test_proof_mode.py` |
| AC7 | `app.py`, `config.py` | `tests/test_auth.py` |
| AC8 | `scripts/bench.py` | порог в CI (soft fail локально) |
| AC9 | `Dockerfile`, `docker-compose.yml`, `scripts/smoke.sh` | CI job `e2e` |
| AC10 | `tests/test_redteam.py` | 0 совпадений значений в upstream-теле |
| AC11 | `.github/workflows/ci.yml` | GitHub Actions |
| AC12 | `audit.py` | `tests/test_no_values_in_logs.py` |

## Риски

1. **Сплит суррогата в SSE** — решается буфером «хвост ≤ max_token_len» и отдачей только после разрешения.
2. **Ложные срабатывания на ИНН/ОГРН** — чексуммы + требование контекста («ИНН» рядом) для 10-значных.
3. **ФИО без словаря** — в MVP только словарные имена/отчества; recall по ФИО честно ниже, выносим в P2.
4. **httpx + SSE** — используем `client.stream`, не читаем весь ответ.
5. **Python 3.14 в окружении** — целимся 3.12+, тестируем на 3.12/3.13 в CI, локально 3.14.
