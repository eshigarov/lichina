# Задачи 001 — MVP

Порядок такой, что после каждого шага репозиторий остаётся рабочим.

## T1. Каркас (10 мин)
- [ ] `pyproject.toml`, `.gitignore`, `LICENSE`, `README.md`
- [ ] `src/lichina/__init__.py`, `config.py`
- **Готово:** `pip install -e .` проходит, `python -c "import lichina"` работает.

## T2. Детекторы: чексуммы и regex (20 мин)
- [ ] `detectors/checksums.py`: Луна, ИНН(10/12), СНИЛС, ОГРН(13/15)
- [ ] `detectors/regex_ru.py`: карта, телефон, email, паспорт, ИНН, СНИЛС, ОГРН, КПП, БИК, р/с, индекс
- [ ] `detectors/base.py`: `Finding`, `Pipeline` с приоритетами и слиянием пересечений
- **Готово:** unit-тесты на валидные/невалидные значения зелёные.

## T3. Словарь + ФИО (15 мин)
- [ ] `detectors/names.py`: словарь имён/отчеств, паттерн «Имя Отчество Фамилия» и перестановки
- [ ] `detectors/dictionary.py`: термины из YAML
- **Готово:** тест на 6 форматов ФИО + отсечение «Иван Петров» в составе названия компании.

## T4. Токенизатор + vault (20 мин)
- [ ] `crypto.py`: AES-256-GCM, ключ из env
- [ ] `vault.py`: SQLite, таблица `(dossier, token, ciphertext)`, TTL, индекс
- [ ] `tokenizer.py`: суррогаты `PREFIX_base32`, консистентность, режимы token/mask/hash
- **Готово:** `test_vault_encrypted_at_rest` и `test_consistency_within_dossier`.

## T5. Детокенизация + постобработка (15 мин)
- [ ] `detokenize.py`: поиск по границам слова, fuzzy по 1 символу, сохранение регистра
- [ ] `postprocess.py`: лишние пробелы, двойные предлоги, пунктуация вокруг подстановки
- **Готово:** `test_roundtrip_restores`.

## T6. Прокси (20 мин)
- [ ] `app.py`: auth, `X-Dossier-Id`, `X-Reidentify-Response`, `/healthz`
- [ ] `proxy.py`: detect → tokenize → upstream → detokenize, проброс неизвестных полей
- **Готово:** `test_no_plaintext_upstream`, `test_proof_mode`, `test_auth`.

## T7. Стриминг (20 мин)
- [ ] `streaming.py`: SSE-парсер, буфер хвоста, безопасная выдача
- **Готово:** `test_stream_split_token`, `test_stream_no_partial_leak`.

## T8. Корпус и метрики (20 мин)
- [ ] `tests/corpus/ru_pii.yaml`: ≥ 200 кейсов с разметкой
- [ ] `scripts/eval_corpus.py`: recall/precision по типам
- **Готово:** recall ≥ 0.95, precision ≥ 0.95 на «жёстких» типах.

## T9. Red-team и аудит (15 мин)
- [ ] `tests/test_redteam.py`: ≥ 20 атакующих промптов
- [ ] `audit.py`, `test_no_values_in_logs`
- **Готово:** 0 утечек.

## T10. Docker + бенч (15 мин)
- [ ] `Dockerfile`, `docker-compose.yml`, mock upstream, `scripts/smoke.sh`
- [ ] `scripts/bench.py`
- **Готово:** смоук проходит, p95 ≤ 150 мс.

## T11. CI и публикация (15 мин)
- [ ] `.github/workflows/ci.yml`: ruff, mypy, pytest (3.12/3.13), e2e
- [ ] `README`, `SECURITY.md`, `CONTRIBUTING.md`, PR-шаблон
- **Готово:** CI зелёный, репозиторий запушен.
