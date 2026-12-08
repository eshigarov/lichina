# Security policy

## Reporting a vulnerability

Email **security@example.com** (replace before publishing) with a description and a
minimal reproduction. Do not open a public issue for vulnerabilities.

We aim to acknowledge within 72 hours.

## Threat model (MVP)

In scope:

- Plaintext PII leaving the trust zone inside LLM requests.
- Token-to-value mapping disclosure (vault at rest, backups, logs).
- Cross-dossier token reuse / correlation.
- Prompt-injection attempts to make the model reveal surrogates.

Out of scope for now:

- Compromised host with root access (vault key is readable there by design).
- Chosen-plaintext attacks against the token derivation.
- Side channels in the LLM provider.

## Known limitations

- If `LICHINA_KEY` is lost, stored values are unrecoverable.
- Regex detectors cannot see PII that has no format (e.g. a bare surname).
- A surrogate that a model mangles beyond one character will not be restored.
