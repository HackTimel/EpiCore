"""Write the demo profiles' past BNPL credits to the registry.

    python seed.py            # real transactions on testnet-10 (needs testnet KAS)
    python seed.py --offline  # local cache only, for a demo without funds
"""
from __future__ import annotations

import logging
import os
import sys

from demo_profiles import Profile, load_profiles
from registry import OfflineWriter, get_history, record_credit

DEFAULT_EXPLORER = "https://tn10.kaspa.stream/transactions/"


def seed(profiles: dict[str, Profile], writer=None, reader=None, cache=None, secret=None) -> list[tuple[str, str]]:
    """Record each profile's history once (idempotent). Returns (profile key, txid) pairs written."""
    written = []
    for key, profile in profiles.items():
        existing = get_history(profile.identity, reader=reader, cache=cache, secret=secret)
        if len(existing) >= len(profile.history):
            continue
        for entry in profile.history:
            written.append((key, record_credit(profile.identity, entry, writer=writer, cache=cache, secret=secret)))
    return written


def main(argv: list[str]) -> None:  # pragma: no cover - CLI wrapper
    logging.basicConfig(level=logging.WARNING)
    writer = OfflineWriter() if "--offline" in argv else None
    explorer = os.getenv("KASPA_EXPLORER_URL", DEFAULT_EXPLORER)
    written = seed(load_profiles(), writer=writer)
    for key, txid in written:
        print(f"{key:6} {txid}  {'' if txid.startswith('offline-') else explorer + txid}")
    print(f"{len(written)} credit(s) written.")


if __name__ == "__main__":  # pragma: no cover
    main(sys.argv[1:])
