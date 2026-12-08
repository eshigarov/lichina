## What

<!-- one paragraph -->

## Why

<!-- link to .specify/specs/... or an issue -->

## How verified

- [ ] `pytest -q`
- [ ] `python scripts/eval_corpus.py` → PASS
- [ ] `ruff check .` and `mypy src`
- [ ] If streaming/vault touched: leak test added or updated

## Checklist

- [ ] No real PII in tests or fixtures
- [ ] No secrets committed
- [ ] Acceptance criteria in `spec.md` updated if behaviour changed
