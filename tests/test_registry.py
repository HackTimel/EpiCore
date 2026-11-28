from decimal import Decimal

import pytest

import registry
from registry import (
    CreditRecord,
    LocalCache,
    RestReader,
    compute_anon_id,
    decode_payload,
    encode_payload,
    get_total,
    record_credit,
    to_cents,
)

SECRET = "test-consortium-secret"
ANON_A = "a" * 64
ANON_B = "b" * 64


# ---------- Fakes (Dependency Inversion: the registry never needs the real network in tests) ----------

class FakeWriter:
    def __init__(self, txid="tx-new"):
        self.txid = txid
        self.payloads = []

    def submit(self, payload: bytes) -> str:
        self.payloads.append(payload)
        return self.txid


class FakeReader:
    def __init__(self, records=None, error=None):
        self.records = records or []
        self.error = error

    def fetch_records(self):
        if self.error:
            raise self.error
        return list(self.records)


class FakeResponse:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


class FakeSession:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append(params)
        offset = params["offset"]
        return FakeResponse(self.pages.get(offset, []))


def make_record(anon_id=ANON_A, cents=10000, provider="Klarna", txid="tx1"):
    return CreditRecord(anon_id=anon_id, amount_cents=cents, provider=provider, timestamp=1, txid=txid)


# ---------- compute_anon_id ----------

def test_anon_id_is_deterministic_64_hex():
    # Arrange / Act
    first = compute_anon_id("Alice Martin", "2001-05-14", "AB123456", SECRET)
    second = compute_anon_id("Alice Martin", "2001-05-14", "AB123456", SECRET)
    # Assert
    assert first == second
    assert len(first) == 64 and int(first, 16) >= 0


def test_anon_id_ignores_case_spaces_and_accents():
    reference = compute_anon_id("Élodie Dupont", "1999-01-02", "AB 123 456", SECRET)
    variant = compute_anon_id("  elodie   DUPONT ", "1999-01-02", "ab123456", SECRET)
    assert reference == variant


def test_anon_id_depends_on_secret():
    assert compute_anon_id("A B", "2000-01-01", "X1", SECRET) != compute_anon_id("A B", "2000-01-01", "X1", "other")


@pytest.mark.parametrize("name,birth,doc,secret", [
    ("", "2000-01-01", "X1", SECRET),
    ("A B", "01/01/2000", "X1", SECRET),
    ("A B", "2000-01-01", "", SECRET),
    ("A B", "2000-01-01", "X1", ""),
])
def test_anon_id_rejects_invalid_input(name, birth, doc, secret):
    with pytest.raises(ValueError):
        compute_anon_id(name, birth, doc, secret)


# ---------- to_cents ----------

@pytest.mark.parametrize("amount,expected", [("49.99", 4999), (120, 12000), (Decimal("0.01"), 1), (19.9, 1990)])
def test_to_cents_converts_euros(amount, expected):
    assert to_cents(amount) == expected


@pytest.mark.parametrize("amount", [0, -5, "abc", "1.001"])
def test_to_cents_rejects_invalid_amounts(amount):
    with pytest.raises(ValueError):
        to_cents(amount)


# ---------- payload ----------

def test_payload_roundtrip_and_is_compact():
    # Arrange
    record = make_record(txid=None)
    # Act
    payload = encode_payload(record)
    decoded = decode_payload(payload.hex(), txid="tx9")
    # Assert
    assert len(payload) < 200
    assert decoded == CreditRecord(ANON_A, 10000, "Klarna", 1, "tx9")


@pytest.mark.parametrize("hex_payload", [
    "", None, "zz-not-hex", b"hello world".hex(),
    b'{"app":"other","v":1}'.hex(),
    b'{"app":"bnpl-reg","v":1,"id":"short","amt":5,"p":"X","ts":1}'.hex(),
    b'{"app":"bnpl-reg","v":1,"id":"' + b"a" * 64 + b'","amt":-5,"p":"X","ts":1}',
])
def test_decode_ignores_foreign_or_invalid_payloads(hex_payload):
    if isinstance(hex_payload, bytes):
        hex_payload = hex_payload.hex()
    assert decode_payload(hex_payload, txid="t") is None


# ---------- record_credit ----------

def test_record_credit_writes_payload_and_caches(tmp_path):
    # Arrange
    writer = FakeWriter(txid="tx-abc")
    cache = LocalCache(tmp_path / "cache.json")
    # Act
    txid = record_credit(ANON_A, "250.50", "Alma", writer=writer, cache=cache)
    # Assert
    assert txid == "tx-abc"
    written = decode_payload(writer.payloads[0].hex(), txid=txid)
    assert (written.anon_id, written.amount_cents, written.provider) == (ANON_A, 25050, "Alma")
    assert cache.load() == [written]


@pytest.mark.parametrize("anon_id,provider", [("not-a-hash", "Alma"), (ANON_A, ""), (ANON_A, "x" * 41)])
def test_record_credit_validates_inputs(tmp_path, anon_id, provider):
    writer = FakeWriter()
    with pytest.raises(ValueError):
        record_credit(anon_id, 10, provider, writer=writer, cache=LocalCache(tmp_path / "c.json"))
    assert writer.payloads == []


# ---------- get_total ----------

def test_get_total_sums_only_matching_person(tmp_path):
    reader = FakeReader([make_record(cents=10000, txid="1"), make_record(ANON_B, 99999, txid="2"),
                         make_record(cents=5050, provider="Oney", txid="3")])
    total = get_total(ANON_A, reader=reader, cache=LocalCache(tmp_path / "c.json"))
    assert total == Decimal("150.50")


def test_get_total_deduplicates_chain_and_cache_by_txid(tmp_path):
    # Arrange: tx "1" is both on-chain and cached; tx "2" is only cached (not yet indexed)
    cache = LocalCache(tmp_path / "c.json")
    cache.add(make_record(cents=10000, txid="1"))
    cache.add(make_record(cents=2000, txid="2"))
    reader = FakeReader([make_record(cents=10000, txid="1")])
    # Act / Assert
    assert get_total(ANON_A, reader=reader, cache=cache) == Decimal("120.00")


def test_get_total_falls_back_to_cache_when_indexer_down(tmp_path):
    cache = LocalCache(tmp_path / "c.json")
    cache.add(make_record(cents=3000, txid="1"))
    reader = FakeReader(error=ConnectionError("api down"))
    assert get_total(ANON_A, reader=reader, cache=cache) == Decimal("30.00")


def test_get_total_unknown_person_is_zero(tmp_path):
    assert get_total(ANON_B, reader=FakeReader(), cache=LocalCache(tmp_path / "c.json")) == Decimal("0")


# ---------- LocalCache ----------

def test_local_cache_missing_or_corrupt_file_is_empty(tmp_path):
    assert LocalCache(tmp_path / "missing.json").load() == []
    corrupt = tmp_path / "bad.json"
    corrupt.write_text("{not json", encoding="utf-8")
    assert LocalCache(corrupt).load() == []


# ---------- KaspaWriter (network replaced by fakes) ----------

TEST_KEY = "11" * 32  # throwaway key, never funded


def test_kaspa_writer_derives_testnet_address():
    writer = registry.KaspaWriter(TEST_KEY)
    assert writer.address.startswith("kaspatest:")


def test_kaspa_writer_retries_then_succeeds(monkeypatch):
    # Arrange: first node hangs, second one accepts the transaction
    writer = registry.KaspaWriter(TEST_KEY)
    outcomes = [TimeoutError("node hung"), "txid-ok"]

    async def fake_submit_once(payload):
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(writer, "_submit_once", fake_submit_once)
    # Act / Assert
    assert writer.submit(b"x") == "txid-ok"


def test_kaspa_writer_gives_up_after_max_attempts(monkeypatch):
    writer = registry.KaspaWriter(TEST_KEY)
    monkeypatch.setattr(registry, "MAX_ATTEMPTS", 2)

    async def always_fail(payload):
        raise TimeoutError("down")

    monkeypatch.setattr(writer, "_submit_once", always_fail)
    with pytest.raises(ConnectionError):
        writer.submit(b"x")


def test_missing_private_key_gives_clear_error(monkeypatch):
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv("KASPA_PRIVATE_KEY", raising=False)
    with pytest.raises(RuntimeError, match="KASPA_PRIVATE_KEY"):
        registry.default_writer()


# ---------- RestReader ----------

def test_rest_reader_paginates_and_decodes(monkeypatch):
    # Arrange
    monkeypatch.setattr(registry, "API_PAGE_SIZE", 2)
    ours = encode_payload(make_record(txid=None)).hex()
    pages = {
        0: [{"transaction_id": "t1", "payload": ours, "is_accepted": True},
            {"transaction_id": "t2", "payload": "", "is_accepted": True}],
        2: [{"transaction_id": "t3", "payload": ours, "is_accepted": False},
            {"transaction_id": "t4", "payload": ours, "is_accepted": True}],
        4: [],
    }
    session = FakeSession(pages)
    reader = RestReader("https://api.example", "kaspatest:addr", session=session)
    # Act
    records = reader.fetch_records()
    # Assert: rejected tx (t3) and non-registry tx (t2) are ignored
    assert [r.txid for r in records] == ["t1", "t4"]
    assert [c["offset"] for c in session.calls] == [0, 2, 4]
