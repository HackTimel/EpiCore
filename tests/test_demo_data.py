import json
from datetime import date

import pytest

from ficp import is_ficp_registered
from models import Identity
from demo_profiles import load_profiles, to_cents
from registry import LocalCache, OfflineWriter, get_history
from seed import seed

TODAY = date(2026, 11, 28)
SECRET = "test-secret"


class EmptyReader:
    def fetch_raw(self):
        return []


# ---------- profiles ----------

def test_loads_the_four_demo_profiles_with_cents_and_dates():
    # Act
    profiles = load_profiles(today=TODAY)
    # Assert
    assert set(profiles) == {"lea", "tom", "karim", "julie"}
    karim = profiles["karim"]
    assert [e.granted_on for e in karim.history] == [date(2026, 11, 3), date(2026, 11, 13), date(2026, 11, 23)]
    assert karim.demo_request.amount_cents == 60000
    assert karim.demo_request.declared_income_cents == 210000
    assert profiles["lea"].history == []


@pytest.mark.parametrize("value,expected", [("49.99", 4999), ("1500", 150000), ("0.5", 50)])
def test_to_cents(value, expected):
    assert to_cents(value) == expected


@pytest.mark.parametrize("value", ["abc", "1.001", None])
def test_to_cents_rejects_bad_values(value):
    with pytest.raises(ValueError):
        to_cents(value)


def test_invalid_profile_file_raises_clear_error(tmp_path):
    (tmp_path / "broken.json").write_text(json.dumps({"label": "x"}), encoding="utf-8")
    with pytest.raises(ValueError, match="broken"):
        load_profiles(tmp_path, today=TODAY)


# ---------- FICP mock ----------

def test_ficp_matches_julie_only_whatever_the_spelling():
    profiles = load_profiles(today=TODAY)
    julie = profiles["julie"].identity
    assert is_ficp_registered(julie)
    assert is_ficp_registered(Identity("  JULIE moreau ", julie.birth_date, julie.id_number.lower()))
    assert not is_ficp_registered(profiles["tom"].identity)


def test_ficp_missing_file_means_nobody_registered(tmp_path):
    assert not is_ficp_registered(Identity("A B", "2000-01-01", "X1"), tmp_path / "none.json")


# ---------- seed ----------

def test_seed_offline_writes_history_once(tmp_path):
    # Arrange
    profiles = load_profiles(today=TODAY)
    cache = LocalCache(tmp_path / "cache.json")
    deps = dict(writer=OfflineWriter(), reader=EmptyReader(), cache=cache, secret=SECRET)
    # Act
    first = seed(profiles, **deps)
    second = seed(profiles, **deps)
    # Assert
    assert len(first) == 4   # tom 1 + karim 3
    assert second == []      # idempotent
    karim = get_history(profiles["karim"].identity, reader=EmptyReader(), cache=cache, secret=SECRET)
    assert [e.provider for e in karim] == ["Klarna", "Oney", "Alma"]
