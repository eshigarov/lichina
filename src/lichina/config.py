"""Configuration from environment variables.

Deliberately dependency-light: no pydantic-settings, plain os.environ.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

DEFAULT_KINDS = [
    "PER",
    "INN",
    "SNL",
    "OGR",
    "KPP",
    "CRD",
    "PSP",
    "TEL",
    "EML",
    "ADR",
    "ACC",
    "BIK",
    "ZIP",
    "ORG",
    "SEC",
]


_DEFAULTS = {
    "upstream_url": "https://api.openai.com/v1",
    "db_path": ".lichina/vault.db",
    "ttl_seconds": str(7 * 24 * 3600),
    "max_hold": "24",
    "request_timeout": "120.0",
    "purge_interval": "3600",
}


def _parse_auth(raw: str) -> dict[str, str]:
    """Parse LICHINA_AUTH="token1=dossier-a,token2=dossier-b"."""
    out: dict[str, str] = {}
    for pair in raw.split(","):
        pair = pair.strip()
        if not pair:
            continue
        if "=" not in pair:
            raise ValueError(f"bad LICHINA_AUTH entry: {pair!r} (expected token=dossier)")
        token, dossier = pair.split("=", 1)
        if not token or not dossier:
            raise ValueError(f"bad LICHINA_AUTH entry: {pair!r}")
        out[token.strip()] = dossier.strip()
    return out


@dataclass(slots=True)
class Config:
    upstream_url: str = "https://api.openai.com/v1"
    upstream_api_key: str | None = None
    auth: dict[str, str] = field(default_factory=dict)
    master_key_b64: str | None = None
    old_keys_b64: str | None = None
    token_key_b64: str | None = None
    db_path: str = ".lichina/vault.db"
    ttl_seconds: int = 7 * 24 * 3600
    max_hold: int = 24
    enable_ner: bool = False
    dictionary: list[str] = field(default_factory=list)
    request_timeout: float = 120.0
    policy_path: str | None = None
    capture_path: str | None = None
    admin_token: str | None = None
    purge_interval: int = 3600

    @classmethod
    def from_env(cls, require_auth: bool = True) -> Config:
        raw_auth = os.environ.get("LICHINA_AUTH", "").strip()
        cfg = cls(
            upstream_url=os.environ.get("LICHINA_UPSTREAM_URL", _DEFAULTS["upstream_url"]).rstrip(
                "/"
            ),
            upstream_api_key=os.environ.get("LICHINA_UPSTREAM_KEY") or None,
            auth=_parse_auth(raw_auth) if raw_auth else {},
            master_key_b64=os.environ.get("LICHINA_KEY") or None,
            old_keys_b64=os.environ.get("LICHINA_OLD_KEYS") or None,
            token_key_b64=os.environ.get("LICHINA_TOKEN_KEY") or None,
            db_path=os.environ.get("LICHINA_DB", _DEFAULTS["db_path"]),
            ttl_seconds=int(os.environ.get("LICHINA_TTL", _DEFAULTS["ttl_seconds"])),
            max_hold=int(os.environ.get("LICHINA_MAX_HOLD", _DEFAULTS["max_hold"])),
            enable_ner=os.environ.get("LICHINA_NER", "").lower() in {"1", "true", "yes"},
            dictionary=[
                s.strip() for s in os.environ.get("LICHINA_DICT", "").split("|") if s.strip()
            ],
            request_timeout=float(os.environ.get("LICHINA_TIMEOUT", _DEFAULTS["request_timeout"])),
            policy_path=os.environ.get("LICHINA_POLICY") or None,
            capture_path=os.environ.get("LICHINA_CAPTURE") or None,
            admin_token=os.environ.get("LICHINA_ADMIN_TOKEN") or None,
            purge_interval=int(
                os.environ.get("LICHINA_PURGE_INTERVAL", _DEFAULTS["purge_interval"])
            ),
        )
        if require_auth and not cfg.auth:
            raise RuntimeError("LICHINA_AUTH is required, e.g. LICHINA_AUTH='dev-token=demo'")
        return cfg
