# План 002 — NER

| Файл | Изменение |
|---|---|
| `src/lichina/detectors/ner.py` | адаптер Natasha, маппинг PER/ORG, фильтры |
| `src/lichina/detectors/__init__.py` | `build_pipeline(enable_ner=True)` (уже есть) |
| `src/lichina/config.py` | `LICHINA_NER` (уже есть) |
| `tests/test_ner.py` | 7 тестов, `importorskip("natasha")` |
| `scripts/eval_corpus.py` | флаг `--ner`, блоки base/hard |
| `scripts/gen_corpus.py` | hard-кейсы и негативные контроли |
| `scripts/bench.py` | флаг `--ner` |
| `.github/workflows/ci.yml` | джоба `ner` |

Порядок: адаптер → фильтры → корпус → eval → тесты → CI.
