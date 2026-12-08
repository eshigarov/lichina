# Contributing

## Workflow

1. Every non-trivial change starts as a spec in `.specify/specs/<NNN>-<slug>/`
   (see `.specify/memory/constitution.md`).
2. Branch: `feat/<slug>`, `fix/<slug>`, `docs/<slug>`.
3. Commits follow Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`).
4. Open a PR; CI must be green. Describe what changed and which acceptance
   criteria it closes.

## Local checks

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
mypy src
python scripts/gen_corpus.py && pytest -q
python scripts/eval_corpus.py     # must print RESULT: PASS
```

## Rules of thumb

- No real personal data in tests, ever. Use `scripts/gen_corpus.py`.
- New detector → new corpus cases → updated metrics.
- Any change touching tokenization, vault or detokenization needs a leak test.
