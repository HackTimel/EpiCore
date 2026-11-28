"""Shared BNPL credit registry on Kaspa testnet-10.

Write path: the Kaspa Python SDK builds a self-send transaction carrying a small JSON payload.
Read path: the Kaspa node RPC cannot list an address's history, so we read the public
REST indexer and merge it with a local cache of what we wrote ourselves.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import sys
import time
import unicodedata
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable, Optional, Protocol

logger = logging.getLogger(__name__)

APP_TAG = "bnpl-reg"
PAYLOAD_VERSION = 1
MAX_PROVIDER_LEN = 40
API_PAGE_SIZE = 500
HTTP_TIMEOUT_S = 20
CONNECT_TIMEOUT_S = 15
RPC_TIMEOUT_S = 30
MAX_ATTEMPTS = 5
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class CreditRecord:
    anon_id: str
    amount_cents: int
    provider: str
    timestamp: int
    txid: Optional[str] = None


# ---------------------------------------------------------------- anonymous ID

def _normalize_text(value: str) -> str:
    # Same person must always hash the same: strip accents, case and extra spaces.
    decomposed = unicodedata.normalize("NFKD", value)
    no_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(no_accents.casefold().split())


def compute_anon_id(full_name: str, birth_date: str, id_number: str, secret: str) -> str:
    """HMAC-SHA256(secret, name|birth_date|id_number) as 64 hex chars.

    A keyed hash (not a bare SHA-256) so that outsiders who know someone's identity
    cannot recompute the ID and look them up on the public chain.
    """
    if not secret:
        raise ValueError("ANON_ID_SECRET is required")
    name = _normalize_text(full_name or "")
    doc = re.sub(r"\s+", "", id_number or "").upper()
    if not name or not doc:
        raise ValueError("full_name and id_number are required")
    try:
        birth = date.fromisoformat(birth_date).isoformat()
    except (TypeError, ValueError) as exc:
        raise ValueError("birth_date must be YYYY-MM-DD") from exc
    message = f"{name}|{birth}|{doc}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


# ---------------------------------------------------------------- amounts & payload

def to_cents(amount) -> int:
    """Euros -> integer cents (no floats on-chain, no rounding surprises)."""
    try:
        value = Decimal(str(amount))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid amount: {amount!r}") from exc
    cents = value * 100
    if not cents.is_finite() or cents != cents.to_integral_value() or cents <= 0:
        raise ValueError(f"Amount must be positive with at most 2 decimals: {amount!r}")
    return int(cents)


def _validate(anon_id: str, provider: str) -> None:
    if not isinstance(anon_id, str) or not _HEX64.match(anon_id):
        raise ValueError("anon_id must be 64 lowercase hex chars")
    if not isinstance(provider, str) or not provider.strip() or len(provider) > MAX_PROVIDER_LEN:
        raise ValueError(f"provider must be 1-{MAX_PROVIDER_LEN} characters")


def encode_payload(record: CreditRecord) -> bytes:
    body = {"app": APP_TAG, "v": PAYLOAD_VERSION, "id": record.anon_id,
            "amt": record.amount_cents, "p": record.provider, "ts": record.timestamp}
    return json.dumps(body, separators=(",", ":")).encode("utf-8")


def decode_payload(hex_payload: Optional[str], txid: Optional[str]) -> Optional[CreditRecord]:
    """Return a CreditRecord, or None for any payload that isn't a valid registry entry."""
    if not hex_payload:
        return None
    try:
        body = json.loads(bytes.fromhex(hex_payload).decode("utf-8"))
        if body.get("app") != APP_TAG or body.get("v") != PAYLOAD_VERSION:
            return None
        amount = body["amt"]
        if not isinstance(amount, int) or amount <= 0:
            return None
        _validate(body["id"], body["p"])
        return CreditRecord(body["id"], amount, body["p"], int(body["ts"]), txid)
    except (ValueError, KeyError, TypeError, AttributeError, UnicodeDecodeError):
        return None


# ---------------------------------------------------------------- ports (interfaces)

class CreditWriter(Protocol):
    def submit(self, payload: bytes) -> str: ...


class CreditReader(Protocol):
    def fetch_records(self) -> list[CreditRecord]: ...


# ---------------------------------------------------------------- local cache

class LocalCache:
    """JSON file of records we wrote: covers indexer lag and indexer outages during the demo."""

    def __init__(self, path: Path | str):
        self.path = Path(path)

    def load(self) -> list[CreditRecord]:
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8"))
            return [CreditRecord(**row) for row in rows]
        except FileNotFoundError:
            return []
        except (ValueError, TypeError) as exc:
            logger.warning("Ignoring unreadable cache %s: %s", self.path, exc)
            return []

    def add(self, record: CreditRecord) -> None:
        rows = [asdict(r) for r in self.load()] + [asdict(record)]
        self.path.write_text(json.dumps(rows, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- Kaspa adapters

class RestReader:
    """Reads the registry address history from the public Kaspa REST indexer."""

    def __init__(self, base_url: str, address: str, session=None):
        if session is None:
            import requests
            session = requests.Session()
        self.base_url = base_url.rstrip("/")
        self.address = address
        self.session = session

    def fetch_records(self) -> list[CreditRecord]:
        url = f"{self.base_url}/addresses/{self.address}/full-transactions"
        records, offset = [], 0
        while True:
            params = {"limit": API_PAGE_SIZE, "offset": offset, "resolve_previous_outpoints": "no"}
            response = self.session.get(url, params=params, timeout=HTTP_TIMEOUT_S)
            response.raise_for_status()
            page = response.json()
            for tx in page:
                if tx.get("is_accepted"):
                    record = decode_payload(tx.get("payload"), tx.get("transaction_id"))
                    if record:
                        records.append(record)
            if len(page) < API_PAGE_SIZE:
                return records
            offset += API_PAGE_SIZE


class KaspaWriter:
    """Signs and submits a self-send transaction whose payload is the credit record."""

    def __init__(self, private_key_hex: str, network_id: str = "testnet-10"):
        from kaspa import PrivateKey
        self.network_id = network_id
        self._key = PrivateKey(private_key_hex)
        self.address = self._key.to_address(network_id.split("-")[0]).to_string()

    def submit(self, payload: bytes) -> str:
        return asyncio.run(self._submit_with_retry(payload))

    async def _submit_with_retry(self, payload: bytes) -> str:
        # The Resolver picks a random public node and some hang, so retry on a fresh one.
        last_error: Exception | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                return await self._submit_once(payload)
            except Exception as exc:
                last_error = exc
                logger.warning("Submit attempt %d/%d failed: %r", attempt, MAX_ATTEMPTS, exc)
        raise ConnectionError(f"Could not submit transaction: {last_error!r}")

    async def _submit_once(self, payload: bytes) -> str:
        from kaspa import Resolver, RpcClient, create_transactions
        client = RpcClient(resolver=Resolver(), network_id=self.network_id)
        await asyncio.wait_for(client.connect(), CONNECT_TIMEOUT_S)
        try:
            utxos = await asyncio.wait_for(
                client.get_utxos_by_addresses({"addresses": [self.address]}), RPC_TIMEOUT_S)
            if not utxos["entries"]:
                raise RuntimeError(f"Registry address {self.address} has no funds (use a testnet faucet)")
            built = create_transactions(entries=utxos["entries"], change_address=self.address,
                                        network_id=self.network_id, payload=payload)
            txid = None
            for pending in built["transactions"]:
                pending.sign([self._key])
                txid = await asyncio.wait_for(pending.submit(client), RPC_TIMEOUT_S)
            return txid
        finally:
            try:
                await asyncio.wait_for(client.disconnect(), 5)
            except Exception:
                pass


# ---------------------------------------------------------------- configuration

def _env(name: str) -> str:
    from dotenv import load_dotenv
    load_dotenv()
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing {name} in environment / .env (see .env.example)")
    return value


def default_cache() -> LocalCache:
    return LocalCache(os.getenv("REGISTRY_CACHE", ".registry_cache.json"))


def default_writer() -> KaspaWriter:
    return KaspaWriter(_env("KASPA_PRIVATE_KEY"), os.getenv("KASPA_NETWORK", "testnet-10"))


def default_reader() -> RestReader:
    address = default_writer().address
    return RestReader(os.getenv("KASPA_API_URL", "https://api-tn10.kaspa.org"), address)


# ---------------------------------------------------------------- public API

def record_credit(anon_id: str, amount, provider: str,
                  writer: Optional[CreditWriter] = None, cache: Optional[LocalCache] = None) -> str:
    """Record a new credit on Kaspa. Returns the transaction id."""
    _validate(anon_id, provider)
    record = CreditRecord(anon_id, to_cents(amount), provider.strip(), int(time.time()))
    writer = writer or default_writer()
    cache = cache or default_cache()
    txid = writer.submit(encode_payload(record))
    cache.add(CreditRecord(record.anon_id, record.amount_cents, record.provider, record.timestamp, txid))
    return txid


def _merge_by_txid(*sources: Iterable[CreditRecord]) -> list[CreditRecord]:
    merged: dict[str, CreditRecord] = {}
    for source in sources:
        for record in source:
            merged.setdefault(record.txid, record)
    return list(merged.values())


def get_records(anon_id: str, reader: Optional[CreditReader] = None,
                cache: Optional[LocalCache] = None) -> list[CreditRecord]:
    reader = reader or default_reader()
    cache = cache or default_cache()
    try:
        chain = reader.fetch_records()
    except Exception as exc:
        logger.warning("Indexer unavailable, using local cache only: %r", exc)
        chain = []
    return [r for r in _merge_by_txid(chain, cache.load()) if r.anon_id == anon_id]


def get_total(anon_id: str, reader: Optional[CreditReader] = None,
              cache: Optional[LocalCache] = None) -> Decimal:
    """Total outstanding BNPL credit (in euros) recorded for this person, all providers."""
    cents = sum(r.amount_cents for r in get_records(anon_id, reader, cache))
    return (Decimal(cents) / 100).quantize(Decimal("0.01"))


if __name__ == "__main__":  # pragma: no cover - manual CLI
    logging.basicConfig(level=logging.INFO)
    if len(sys.argv) == 2 and sys.argv[1] == "address":
        print(default_writer().address)
    elif len(sys.argv) == 2:
        print(f"Total: {get_total(sys.argv[1])} EUR")
    else:
        print("Usage: python registry.py address | python registry.py <anon_id>")
