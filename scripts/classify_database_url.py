#!/usr/bin/env python3
"""Classify DATABASE_URL without printing secrets. For local verification only."""

from __future__ import annotations

import os
from urllib.parse import parse_qs, urlparse


def main() -> None:
    db = os.environ.get("DATABASE_URL", "")
    print("DATABASE_URL_set", bool(db), "len", len(db))
    print("LAB_API_TOKEN_set", bool(os.environ.get("LAB_API_TOKEN")))
    print("AGENTMAIL_API_KEY_set", bool(os.environ.get("AGENTMAIL_API_KEY")))
    print("LAB_DRY_RUN_set", "LAB_DRY_RUN" in os.environ)
    print("NVIDIA_MODEL_set", bool(os.environ.get("NVIDIA_MODEL")))
    if not db:
        print("DATABASE_URL_EMPTY")
        return
    parsed = urlparse(db)
    query = parse_qs(parsed.query)
    host = parsed.hostname or ""
    print("scheme", parsed.scheme)
    print("host_starts_with_at", host.startswith("@"))
    print("netloc_has_double_at", "@@" in (parsed.netloc or ""))
    print("host_is_supabase", "supabase" in host.lstrip("@"))
    print("host_is_pooler", "pooler" in host.lstrip("@"))
    print("host_suffix", ".".join(host.lstrip("@").split(".")[-4:]) if host else "")
    print("port", parsed.port)
    print("db_path_set", bool(parsed.path and parsed.path != "/"))
    print("user_set", bool(parsed.username))
    print("password_set", bool(parsed.password))
    print("sslmode", (query.get("sslmode") or [None])[0])
    print("query_keys", sorted(query.keys()))
    print("likely_transaction_pooler", parsed.port == 6543)


if __name__ == "__main__":
    main()
