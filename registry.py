"""Shared BNPL credit registry on Kaspa testnet-10 (v2: per-person encryption).

Write path: the Kaspa Python SDK builds a self-send transaction carrying the encrypted record as payload.
Read path: the node RPC cannot list an address's history, so we read the public REST indexer and merge
it with a local cache of what we wrote ourselves (indexer lag, outages during the demo).

Privacy: each record is encrypted with AES-256-GCM under a key derived from the person's identity and a
consortium secret. The key is never stored: a provider can only read someone's records when that person
is present and gives their identity. Nobody can browse the registry (answer to decision 2014-690 DC).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sys
import unicodedata
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Iterable, Optional, Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from models import CreditEntry, Identity

logger = logging.getLogger(__name__)

APP_TAG = "bnpl-reg"
PAYLOAD_VERSION = 2
MAX_PROVIDER_LEN = 40
ALLOWED_INSTALLMENTS = (3, 4)
API_PAGE_SIZE = 500
HTTP_TIMEOUT_S = 20
CONNECT_TIMEOUT_S = 15
RPC_TIMEOUT_S = 30
MAX_ATTEMPTS = 5
VISIBILITY_POLLS = 20
VISIBILITY_POLL_S = 0.5


@dataclass(frozen=True)
class RawRecord:
    """A transaction payload as seen on-chain (still encrypted)."""
    txid: str
    payload_hex: str


# ---------------------------------------------------------------- identity & keys

def _normalize_name(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value or "")
    no_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(no_accents.casefold().split())


def normalize_identity(identity: Identity) -> str:
    """Same person -> same string, whatever the case, accents or spacing."""
    name = _normalize_name(identity.full_name)
    doc = re.sub(r"\s+", "", identity.id_number or "").upper()
    if not name or not doc:
        raise ValueError("full_name and id_number are required")
    try:
        birth = date.fromisoformat(identity.birth_date).isoformat()
    except (TypeError, ValueError) as exc:
        raise ValueError("birth_date must be YYYY-MM-DD") from exc
    return f"{name}|{birth}|{doc}"


def _hmac(secret: str, label: str, identity: Identity) -> bytes:
    if not secret:
        raise ValueError("ANON_ID_SECRET is required")
    message = f"{label}|{normalize_identity(identity)}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).digest()


def compute_anon_id(identity: Identity, secret: str) -> str:
    return _hmac(secret, "id", identity).hex()


def derive_key(identity: Identity, secret: str) -> bytes:
    # Different label than the ID: knowing the public ID reveals nothing about the key.
    return _hmac(secret, "key", identity)


# ---------------------------------------------------------------- payload (encrypted)

def _validate_entry(entry: CreditEntry) -> None:
    if entry.amount_cents <= 0:
        raise ValueError("amount must be positive")
    if entry.installments not in ALLOWED_INSTALLMENTS:
        raise ValueError(f"installments must be one of {ALLOWED_INSTALLMENTS}")
    if not entry.provider.strip() or len(entry.provider) > MAX_PROVIDER_LEN:
        raise ValueError(f"provider must be 1-{MAX_PROVIDER_LEN} characters")
    if entry.declared_income_cents < 0 or entry.declared_expenses_cents < 0:
        raise ValueError("declared income and expenses must be >= 0")


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def encode_payload(entry: CreditEntry, anon_id: str, key: bytes) -> bytes:
    clear = {"p": entry.provider, "a": entry.amount_cents, "i": entry.installments,
             "d": entry.granted_on.isoformat(), "inc": entry.declared_income_cents,
             "exp": entry.declared_expenses_cents}
    nonce = secrets.token_bytes(12)
    # The anon_id is authenticated data: a ciphertext cannot be re-filed under another person.
    cipher = AESGCM(key).encrypt(nonce, json.dumps(clear, separators=(",", ":")).encode(), anon_id.encode())
    body = {"app": APP_TAG, "v": PAYLOAD_VERSION, "id": anon_id, "n": _b64(nonce), "c": _b64(cipher)}
    return json.dumps(body, separators=(",", ":")).encode("utf-8")


def _public_body(payload_hex: Optional[str]) -> Optional[dict]:
    """Parse the clear envelope of a registry payload, or None if it isn't one."""
    if not payload_hex:
        return None
    try:
        body = json.loads(bytes.fromhex(payload_hex).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(body, dict) or body.get("app") != APP_TAG or body.get("v") != PAYLOAD_VERSION:
        return None
    return body


def decode_payload(payload_hex: Optional[str], txid: Optional[str], anon_id: str,
                   key: bytes) -> Optional[CreditEntry]:
    """Decrypt one registry record; None for anything that isn't this person's valid record."""
    body = _public_body(payload_hex)
    if body is None or body.get("id") != anon_id:
        return None
    try:
        clear = AESGCM(key).decrypt(base64.b64decode(body["n"]), base64.b64decode(body["c"]),
                                    anon_id.encode())
        data = json.loads(clear)
        entry = CreditEntry(str(data["p"]), int(data["a"]), int(data["i"]), date.fromisoformat(data["d"]),
                            int(data["inc"]), int(data["exp"]), txid)
        _validate_entry(entry)
        return entry
    except (InvalidTag, ValueError, KeyError, TypeError):
        return None


# ---------------------------------------------------------------- ports

class CreditWriter(Protocol):
    def submit(self, payload: bytes) -> str: ...


class RawReader(Protocol):
    def fetch_raw(self) -> list[RawRecord]: ...


# ---------------------------------------------------------------- local cache (ciphertext only)

class LocalCache:
    """JSON file of payloads we wrote. Stores only txid + encrypted payload, never cleartext."""

    def __init__(self, path: Path | str):
        self.path = Path(path)

    def load(self) -> list[RawRecord]:
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8"))
            return [RawRecord(**row) for row in rows]
        except FileNotFoundError:
            return []
        except (ValueError, TypeError) as exc:
            logger.warning("Ignoring unreadable cache %s: %s", self.path, exc)
            return []

    def add(self, raw: RawRecord) -> None:
        rows = [asdict(r) for r in self.load()] + [asdict(raw)]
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

    def fetch_raw(self) -> list[RawRecord]:
        url = f"{self.base_url}/addresses/{self.address}/full-transactions"
        raws, offset = [], 0
        while True:
            params = {"limit": API_PAGE_SIZE, "offset": offset, "resolve_previous_outpoints": "no"}
            response = self.session.get(url, params=params, timeout=HTTP_TIMEOUT_S)
            response.raise_for_status()
            page = response.json()
            raws += [RawRecord(tx["transaction_id"], tx["payload"]) for tx in page
                     if tx.get("is_accepted") and tx.get("payload")]
            if len(page) < API_PAGE_SIZE:
                return raws
            offset += API_PAGE_SIZE


class OfflineWriter:
    """Demo fallback when the wallet has no testnet KAS: records live in the local cache only."""

    def submit(self, payload: bytes) -> str:
        return "offline-" + hashlib.sha256(payload).hexdigest()[:16]


SELF_OUTPUT_SOMPI = 10 * 10**8  # 10 TKAS sent back to the registry address itself


def _pending_transactions(built: dict) -> list:
    # With a single UTXO and no output the SDK builds nothing: fail loudly instead of returning no txid.
    transactions = built["transactions"]
    if not transactions:
        raise RuntimeError(f"No transaction built: {built.get('summary')}")
    return transactions


class KaspaWriter:
    """Signs and submits a self-send transaction whose payload is the encrypted record."""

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

    async def _wait_until_visible(self, client, txid: str) -> None:  # pragma: no cover - live network
        # The next record must spend this transaction's change, not the old UTXO: otherwise two
        # records spend the same coin and the network keeps only one (seen live on testnet-10).
        for _ in range(VISIBILITY_POLLS):
            utxos = await asyncio.wait_for(
                client.get_utxos_by_addresses({"addresses": [self.address]}), RPC_TIMEOUT_S)
            if any(u["outpoint"]["transactionId"] == txid for u in utxos["entries"]):
                return
            await asyncio.sleep(VISIBILITY_POLL_S)
        # Not raising: the transaction was accepted, and a retry would record the credit twice.
        logger.warning("Transaction %s not visible in the UTXO set yet", txid)

    async def _submit_once(self, payload: bytes) -> str:  # pragma: no cover - live network only
        from kaspa import Address, PaymentOutput, Resolver, RpcClient, create_transactions
        client = RpcClient(resolver=Resolver(), network_id=self.network_id)
        await asyncio.wait_for(client.connect(), CONNECT_TIMEOUT_S)
        try:
            utxos = await asyncio.wait_for(
                client.get_utxos_by_addresses({"addresses": [self.address]}), RPC_TIMEOUT_S)
            if not utxos["entries"]:
                raise RuntimeError(f"Registry address {self.address} has no funds (use a testnet faucet)")
            built = create_transactions(entries=utxos["entries"], change_address=self.address,
                                        network_id=self.network_id, payload=payload, priority_fee=0,
                                        outputs=[PaymentOutput(Address(self.address), SELF_OUTPUT_SOMPI)])
            txid = None
            for pending in _pending_transactions(built):
                pending.sign([self._key])
                txid = await asyncio.wait_for(pending.submit(client), RPC_TIMEOUT_S)
            await self._wait_until_visible(client, txid)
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


def default_secret() -> str:
    return _env("ANON_ID_SECRET")


def default_cache() -> LocalCache:
    return LocalCache(os.getenv("REGISTRY_CACHE", ".registry_cache.json"))


def default_writer() -> KaspaWriter:
    return KaspaWriter(_env("KASPA_PRIVATE_KEY"), os.getenv("KASPA_NETWORK", "testnet-10"))


def default_reader() -> RestReader:
    return RestReader(os.getenv("KASPA_API_URL", "https://api-tn10.kaspa.org"), default_writer().address)


# ---------------------------------------------------------------- public API

def record_credit(identity: Identity, entry: CreditEntry, writer: Optional[CreditWriter] = None,
                  cache: Optional[LocalCache] = None, secret: Optional[str] = None) -> str:
    """Encrypt and record a granted credit on Kaspa. Returns the transaction id."""
    _validate_entry(entry)
    secret = secret or default_secret()
    payload = encode_payload(entry, compute_anon_id(identity, secret), derive_key(identity, secret))
    txid = (writer or default_writer()).submit(payload)
    (cache or default_cache()).add(RawRecord(txid, payload.hex()))
    return txid


def _merge_by_txid(*sources: Iterable[RawRecord]) -> list[RawRecord]:
    merged: dict[str, RawRecord] = {}
    for source in sources:
        for raw in source:
            merged.setdefault(raw.txid, raw)
    return list(merged.values())


def get_raw_records(identity: Identity, reader: Optional[RawReader] = None,
                    cache: Optional[LocalCache] = None, secret: Optional[str] = None) -> list[RawRecord]:
    """This person's records exactly as the public chain shows them (encrypted) - for the demo."""
    anon_id = compute_anon_id(identity, secret or default_secret())
    try:
        chain = (reader or default_reader()).fetch_raw()
    except Exception as exc:
        logger.warning("Indexer unavailable, using local cache only: %r", exc)
        chain = []
    merged = _merge_by_txid(chain, (cache or default_cache()).load())
    return [r for r in merged if (_public_body(r.payload_hex) or {}).get("id") == anon_id]


def get_history(identity: Identity, reader: Optional[RawReader] = None,
                cache: Optional[LocalCache] = None, secret: Optional[str] = None) -> list[CreditEntry]:
    """All BNPL credits recorded for this person (all providers), decrypted, oldest first."""
    secret = secret or default_secret()
    anon_id, key = compute_anon_id(identity, secret), derive_key(identity, secret)
    entries = (decode_payload(r.payload_hex, r.txid, anon_id, key)
               for r in get_raw_records(identity, reader, cache, secret))
    return sorted((e for e in entries if e is not None), key=lambda e: (e.granted_on, e.txid or ""))


if __name__ == "__main__":  # pragma: no cover - manual CLI
    logging.basicConfig(level=logging.INFO)
    if sys.argv[1:] == ["address"]:
        print(default_writer().address)
    else:
        print("Usage: python registry.py address")
