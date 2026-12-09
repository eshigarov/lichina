# Lichina browser extension

Manual masking mode: you paste text, press **Замаскировать**, copy the result into a
chat, and press **Восстановить** on the answer.

## Why not automatic interception

Intercepting the network calls of ChatGPT/Claude web means reverse-engineering
proprietary endpoints and their streaming protocols. It breaks on every UI release and
cannot be verified outside a live browser. So this extension does the honest thing:
it is a tool you invoke, not a man-in-the-middle you hope keeps working.

## Install (unpacked)

1. Start the gateway: `lichina serve --port 8787`.
2. Open `chrome://extensions`, enable Developer mode.
3. "Load unpacked" → select this `extension/` directory.
4. Open the popup, set the gateway URL and the bearer token from `LICHINA_AUTH`.

The dossier field is optional: empty means "the dossier this token is bound to".
Filling it with a foreign dossier returns 403 — that is the guard working.

## Permissions

Only `storage` and `host_permissions` for `127.0.0.1`/`localhost`. No content scripts,
no access to any web page, no remote code.

## What is tested

`node --test extension/logic.test.mjs` against a live gateway covers: masking, the
round trip, surrogate stability, a bad token, a foreign dossier, settings validation
and formatting. The popup UI itself is not covered by automated tests — it is a thin
DOM layer over `logic.js`.
