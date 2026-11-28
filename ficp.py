"""Simulated FICP lookup (Banque de France register of repayment incidents).

In production each provider queries the real FICP with its own access. Our registry never stores
FICP data: that would create yet another sensitive central file.
"""
from __future__ import annotations

import json
from pathlib import Path

from models import Identity
from registry import normalize_identity

DEFAULT_PATH = Path(__file__).parent / "data" / "ficp_mock.json"


def is_ficp_registered(identity: Identity, path: Path | str = DEFAULT_PATH) -> bool:
    try:
        rows = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    target = normalize_identity(identity)
    return any(normalize_identity(Identity(**row)) == target for row in rows)
