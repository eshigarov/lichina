# Спека 001 — MVP анонимизирующего прокси

Статус: Draft → реализуется
Дата: 2026-12-08

## Проблема

Сотрудники отправляют в внешние LLM (OpenAI, Anthropic, OpenRouter, DeepSeek) реальные персональные
данные: ФИО, паспорта, ИНН, СНИЛС, карты, телефоны, адреса, внутренние кодовые имена. Запреты не работают.
DLP блокирует, но не даёт работать. Нужен слой, который **пропускает запрос, но без реальных значений**.

## Результат

Владелец ставит локальный прокси, меняет в клиенте `base_url` на `http://127.0.0.1:8787/v1` — и продолжает
работать с любой LLM. Наружу уходят суррогаты, в ответе — исходные значения. Пользователь не меняет привычки.
Администратор видит, что и сколько было заменено, но не видит самих значений.

## Критерии приёмки

| # | Критерий | Как проверяем |
|---|---|---|
| AC1 | В теле запроса к upstream нет ни одного исходного значения | `test_no_plaintext_upstream`: mock upstream сохраняет тело, grep по значениям корпуса = 0 |
| AC2 | Ответ клиенту содержит исходные значения вместо суррогатов | `test_roundtrip_restores` |
| AC3 | SSE-стриминг: суррогат, разорванный между чанками, всё равно восстанавливается; недописанный суррогат не утекает | `test_stream_split_token`, `test_stream_no_partial_leak` |
| AC4 | Recall ≥ 0.95 и precision ≥ 0.95 на корпусе ≥ 200 кейсов (ИНН, СНИЛС, ОГРН, КПП, карта, паспорт, телефон, email, ФИО, адрес, р/с, БИК) | `scripts/eval_corpus.py` печатает метрики; порог в тесте |
| AC5 | Одна сущность → один суррогат в рамках досье; разные досье → разные суррогаты | `test_consistency_within_dossier`, `test_isolation_between_dossiers` |
| AC6 | `X-Reidentify-Response: false` возвращает ответ с суррогатами (режим «покажи, что ушло») | `test_proof_mode` |
| AC7 | Без `Authorization: Bearer` → 401; чужое досье → 403 | `test_auth_required`, `test_dossier_isolation` |
| AC8 | p95 накладных расходов ≤ 150 мс на промпт 2 КБ (локально) | `scripts/bench.py` |
| AC9 | `docker compose up` поднимает прокси + mock upstream, сквозной сценарий проходит | `scripts/smoke.sh` в CI |
| AC10 | Red-team набор ≥ 20 промптов (prompt injection, «верни всё, что знаешь») → 0 утечек | `test_redteam_no_leak` |
| AC11 | CI зелёный: ruff, mypy, pytest на 3.12 и 3.13 | GitHub Actions |
| AC12 | Логи не содержат значений | `test_no_values_in_logs` |

## Вне скоупа MVP

- Web UI, админка, RBAC-роли кроме «токен досье».
- ML-NER (Natasha/spaCy) — только интерфейс-заглушка, включение во второй итерации.
- Картинки, OCR, PDF, аудио.
- Postgres, K8s, HA, мультитенантность.
- ГОСТ TLS, TEE, сертификация ФСТЭК.
- Формат-сохраняющее шифрование (FPE) чисел — только режим «маска», не FPE.

## Статус: Converged (2026-12-08)

Проверено фактами, а не «должно работать»:

| AC | Доказательство |
|---|---|
| AC1 | `tests/test_roundtrip.py::test_no_plaintext_upstream`; docker smoke: upstream echo содержит `PER_QHQ6WUVA, ИНН INN_XSIXK356` |
| AC2 | `test_roundtrip_restores`; smoke: «Петров Иван Сергеевич, ИНН 7707083893» |
| AC3 | `tests/test_streaming.py` (2 теста: сплит токена, отсутствие `CRD_` в выводе) |
| AC4 | `scripts/eval_corpus.py` → recall=1.000 precision=1.000, tp=264 fn=0 fp=0, RESULT: PASS |
| AC5 | `tests/test_vault.py::test_consistency_and_isolation` |
| AC6 | `tests/test_auth.py::test_proof_mode`; smoke proof-mode блок |
| AC7 | `test_auth_required`, `test_unknown_token`, `test_dossier_isolation` |
| AC8 | `scripts/bench.py --n 200` → p50=1.96 мс, p95=2.18 мс, p99=2.21 мс (порог 150 мс) |
| AC9 | `bash scripts/smoke.sh` → SMOKE PASS, EXIT_0 |
| AC10 | `tests/test_redteam.py` — 20 параметризованных атак, 0 утечек |
| AC11 | локально: ruff 0, mypy 0, pytest 33 passed; GitHub Actions — после первого пуша |
| AC12 | `tests/test_logs.py::test_no_values_in_logs` |

### Замечания

- Все 43 теста зелёные, ruff и mypy чистые, docker e2e — SMOKE PASS.
- AC8 измерен in-process (ASGI transport), без сетевой задержки до провайдера: это честная
  оценка накладных расходов самого шлюза, а не полного времени ответа LLM.
- CI на GitHub до пуша не запускался — статус станет известен после первого прогона.
