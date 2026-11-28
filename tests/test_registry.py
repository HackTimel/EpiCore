import json
from datetime import date

import pytest

import registry
from models import CreditEntry, Identity
from registry import (
    LocalCache,
    OfflineWriter,
    RawRecord,
    RestReader,
    compute_anon_id,
    decode_payload,
    derive_key,
    encode_payload,
    get_history,
    normalize_identity,
    record_credit,
)

SECRET = "test-consortium-secret"
LEA = Identity("Léa Martin", "2005-03-02", "AB 123 456")
TOM = Identity("Tom Bernard", "1994-07-19", "CD987654")


def make_entry(amount=12000, provider="Klarna", granted_on=date(2026, 11, 28), installments=3):
    return CreditEntry(provider, amount, installments, granted_on, 70000, 60000)


# ---------- Fakes ----------

class FakeWriter:
    def __init__(self):
        self.payloads = []

    def submit(self, payload: bytes) -> str:
        self.payloads.append(payload)
        return f"tx{len(self.payloads)}"


class FakeReader:
    def __init__(self, raws=None, error=None):
        self.raws, self.error = raws or [], error

    def fetch_raw(self):
        if self.error:
            raise self.error
        return list(self.raws)


class FakeResponse:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


class FakeSession:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url, params=None, timeout=None):
        self.calls.append(params)
        return FakeResponse(self.pages.get(params["offset"], []))


def raw_for(identity, entry, txid):
    anon_id = compute_anon_id(identity, SECRET)
    return RawRecord(txid, encode_payload(entry, anon_id, derive_key(identity, SECRET)).hex())


# ---------- identity, anon_id, key ----------

def test_normalize_identity_ignores_case_accents_spaces():
    variant = Identity("  lea   MARTIN ", "2005-03-02", "ab123456")
    assert normalize_identity(LEA) == normalize_identity(variant) == "lea martin|2005-03-02|AB123456"


@pytest.mark.parametrize("bad", [
    Identity("", "2005-03-02", "X1"), Identity("A B", "02/03/2005", "X1"), Identity("A B", "2005-03-02", " "),
])
def test_normalize_identity_rejects_invalid(bad):
    with pytest.raises(ValueError):
        normalize_identity(bad)


def test_anon_id_and_key_are_deterministic_distinct_and_secret_bound():
    anon_id, key = compute_anon_id(LEA, SECRET), derive_key(LEA, SECRET)
    assert len(anon_id) == 64 and len(key) == 32
    assert anon_id == compute_anon_id(LEA, SECRET) and key == derive_key(LEA, SECRET)
    assert bytes.fromhex(anon_id) != key
    assert compute_anon_id(LEA, "other") != anon_id
    with pytest.raises(ValueError):
        compute_anon_id(LEA, "")


# ---------- encryption ----------

def test_payload_roundtrip_hides_all_credit_data():
    # Arrange
    anon_id, key = compute_anon_id(LEA, SECRET), derive_key(LEA, SECRET)
    entry = make_entry(amount=123456, provider="Klarna")
    # Act
    payload = encode_payload(entry, anon_id, key)
    decoded = decode_payload(payload.hex(), "tx9", anon_id, key)
    # Assert
    assert decoded == CreditEntry("Klarna", 123456, 3, date(2026, 11, 28), 70000, 60000, "tx9")
    assert len(payload) < 400
    public = payload.decode()
    assert "Klarna" not in public and "123456" not in public and "70000" not in public
    assert json.loads(public)["id"] == anon_id


def test_decode_rejects_wrong_key_wrong_id_and_tampering():
    anon_id, key = compute_anon_id(LEA, SECRET), derive_key(LEA, SECRET)
    body = json.loads(encode_payload(make_entry(), anon_id, key))
    other_id, other_key = compute_anon_id(TOM, SECRET), derive_key(TOM, SECRET)
    assert decode_payload(json.dumps(body).encode().hex(), "t", anon_id, other_key) is None
    # Moving Léa's ciphertext under Tom's ID fails: the ID is authenticated data
    moved = dict(body, id=other_id)
    assert decode_payload(json.dumps(moved).encode().hex(), "t", other_id, key) is None
    tampered = dict(body, c=body["c"][:-4] + "AAAA")
    assert decode_payload(json.dumps(tampered).encode().hex(), "t", anon_id, key) is None


@pytest.mark.parametrize("payload_hex", [
    None, "", "zz", b"hello".hex(),
    b'{"app":"bnpl-reg","v":1,"id":"x"}'.hex(),
    b'{"app":"other","v":2}'.hex(),
])
def test_decode_ignores_foreign_payloads(payload_hex):
    assert decode_payload(payload_hex, "t", "a" * 64, b"k" * 32) is None


# ---------- record_credit ----------

def test_record_credit_writes_encrypted_payload_and_caches_no_cleartext(tmp_path):
    # Arrange
    writer, cache = FakeWriter(), LocalCache(tmp_path / "c.json")
    # Act
    txid = record_credit(LEA, make_entry(provider="Alma"), writer=writer, cache=cache, secret=SECRET)
    # Assert
    assert txid == "tx1"
    assert "Alma" not in (tmp_path / "c.json").read_text(encoding="utf-8")
    assert get_history(LEA, reader=FakeReader(), cache=cache, secret=SECRET)[0].provider == "Alma"


@pytest.mark.parametrize("bad", [
    make_entry(amount=0), make_entry(installments=2), make_entry(provider=""), make_entry(provider="x" * 41),
    CreditEntry("Alma", 1000, 3, date(2026, 1, 1), -1, 0),
])
def test_record_credit_rejects_invalid_entry_without_writing(tmp_path, bad):
    writer = FakeWriter()
    with pytest.raises(ValueError):
        record_credit(LEA, bad, writer=writer, cache=LocalCache(tmp_path / "c.json"), secret=SECRET)
    assert writer.payloads == []


# ---------- get_history ----------

def test_history_returns_only_this_person_sorted_and_deduplicated(tmp_path):
    # Arrange: tx2 is both on-chain and cached; tx3 belongs to Tom
    cache = LocalCache(tmp_path / "c.json")
    late, early = make_entry(granted_on=date(2026, 11, 20)), make_entry(granted_on=date(2026, 11, 1))
    cache.add(raw_for(LEA, early, "tx2"))
    reader = FakeReader([raw_for(LEA, late, "tx1"), raw_for(LEA, early, "tx2"), raw_for(TOM, late, "tx3")])
    # Act
    history = get_history(LEA, reader=reader, cache=cache, secret=SECRET)
    # Assert
    assert [e.txid for e in history] == ["tx2", "tx1"]


def test_history_falls_back_to_cache_when_indexer_down(tmp_path):
    cache = LocalCache(tmp_path / "c.json")
    cache.add(raw_for(LEA, make_entry(), "tx1"))
    history = get_history(LEA, reader=FakeReader(error=ConnectionError("down")), cache=cache, secret=SECRET)
    assert [e.txid for e in history] == ["tx1"]


def test_offline_writer_gives_stable_offline_txids(tmp_path):
    cache = LocalCache(tmp_path / "c.json")
    txid = record_credit(LEA, make_entry(), writer=OfflineWriter(), cache=cache, secret=SECRET)
    assert txid.startswith("offline-")
    assert len(get_history(LEA, reader=FakeReader(), cache=cache, secret=SECRET)) == 1


def test_local_cache_missing_or_corrupt_is_empty(tmp_path):
    assert LocalCache(tmp_path / "none.json").load() == []
    bad = tmp_path / "bad.json"
    bad.write_text("{oops", encoding="utf-8")
    assert LocalCache(bad).load() == []


# ---------- RestReader ----------

def test_rest_reader_paginates_and_keeps_accepted_payload_txs(monkeypatch):
    monkeypatch.setattr(registry, "API_PAGE_SIZE", 2)
    pages = {
        0: [{"transaction_id": "t1", "payload": "aa", "is_accepted": True},
            {"transaction_id": "t2", "payload": "", "is_accepted": True}],
        2: [{"transaction_id": "t3", "payload": "bb", "is_accepted": False},
            {"transaction_id": "t4", "payload": "cc", "is_accepted": True}],
        4: [],
    }
    session = FakeSession(pages)
    raws = RestReader("https://api.example", "kaspatest:addr", session=session).fetch_raw()
    assert raws == [RawRecord("t1", "aa"), RawRecord("t4", "cc")]
    assert [c["offset"] for c in session.calls] == [0, 2, 4]


# ---------- KaspaWriter (network replaced) ----------

TEST_KEY = "11" * 32  # throwaway key, never funded


def test_kaspa_writer_derives_testnet_address():
    assert registry.KaspaWriter(TEST_KEY).address.startswith("kaspatest:")


def test_kaspa_writer_retries_then_succeeds(monkeypatch):
    writer = registry.KaspaWriter(TEST_KEY)
    outcomes = [TimeoutError("hung"), "txid-ok"]

    async def fake_submit_once(payload):
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(writer, "_submit_once", fake_submit_once)
    assert writer.submit(b"x") == "txid-ok"


def test_kaspa_writer_gives_up_after_max_attempts(monkeypatch):
    writer = registry.KaspaWriter(TEST_KEY)
    monkeypatch.setattr(registry, "MAX_ATTEMPTS", 2)

    async def always_fail(payload):
        raise TimeoutError("down")

    monkeypatch.setattr(writer, "_submit_once", always_fail)
    with pytest.raises(ConnectionError):
        writer.submit(b"x")


def test_nothing_built_raises_instead_of_returning_no_txid():
    with pytest.raises(RuntimeError, match="No transaction"):
        registry._pending_transactions({"transactions": [], "summary": None})
    assert registry._pending_transactions({"transactions": ["tx"]}) == ["tx"]


def test_missing_env_values_give_clear_errors(monkeypatch):
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv("KASPA_PRIVATE_KEY", raising=False)
    monkeypatch.delenv("ANON_ID_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="KASPA_PRIVATE_KEY"):
        registry.default_writer()
    with pytest.raises(RuntimeError, match="ANON_ID_SECRET"):
        registry.default_secret()
