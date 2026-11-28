"""AI solvency check: computes a personal BNPL limit from bank transactions.

Step 2 of the project — interface only for now.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True)
class Decision:
    accepted: bool
    limit: Decimal
    current_total: Decimal
    requested: Decimal
    explanation: str


def compute_limit(transactions_csv: Path | str) -> tuple[Decimal, str]:
    """Return (personal BNPL limit in EUR, human-readable reasoning)."""
    raise NotImplementedError("Step 2: AI limit computation")


def decide(limit: Decimal, current_total: Decimal, requested: Decimal, reasoning: str) -> Decision:
    """Accept only if current_total + requested <= limit."""
    raise NotImplementedError("Step 2: decision rule")
