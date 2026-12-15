import threading

import pytest

from app.market import PriceCache, PriceUpdate


def test_first_update_sets_reference_to_first_price_and_flat_direction() -> None:
    cache = PriceCache()
    entry = cache.update("AAPL", 190.0, timestamp=1.0)
    assert entry.price == 190.0
    assert entry.previous_price == 190.0
    assert entry.reference_price == 190.0
    assert entry.direction == "flat"
    assert entry.change == 0.0
    assert entry.day_change_percent == 0.0


def test_reference_price_kept_when_omitted() -> None:
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    cache.update("AAPL", 191.0)
    entry = cache.update("AAPL", 189.0)
    assert entry.reference_price == 190.0
    assert entry.previous_price == 191.0
    assert entry.direction == "down"


def test_explicit_reference_price_on_first_update() -> None:
    cache = PriceCache()
    entry = cache.update("AAPL", 190.52, reference_price=189.97)
    assert entry.reference_price == 189.97
    assert entry.day_change_percent == pytest.approx(0.2895, abs=1e-4)


def test_explicit_reference_price_overrides_stored_value() -> None:
    cache = PriceCache()
    cache.update("AAPL", 190.0, reference_price=180.0)
    entry = cache.update("AAPL", 191.0, reference_price=185.0)
    assert entry.reference_price == 185.0
    # ...and is kept by a later update that omits it.
    assert cache.update("AAPL", 192.0).reference_price == 185.0


def test_reference_price_resets_after_remove_and_readd() -> None:
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    cache.update("AAPL", 200.0)
    cache.remove("AAPL")
    assert cache.get("AAPL") is None
    entry = cache.update("AAPL", 210.0)
    assert entry.reference_price == 210.0
    assert entry.previous_price == 210.0


def test_version_bumps_on_every_write() -> None:
    cache = PriceCache()
    assert cache.version == 0
    cache.update("AAPL", 190.0)
    cache.update("AAPL", 190.0)
    assert cache.version == 2
    cache.remove("AAPL")
    assert cache.version == 3
    cache.remove("AAPL")  # nothing to remove: no change
    assert cache.version == 3


def test_tickers_are_case_insensitive() -> None:
    cache = PriceCache()
    cache.update(" aapl ", 190.0)
    assert "AAPL" in cache
    assert "aapl" in cache
    assert cache.get_price("Aapl") == 190.0
    assert list(cache.get_all()) == ["AAPL"]


def test_prices_rounded_to_cents() -> None:
    cache = PriceCache()
    entry = cache.update("AAPL", 190.123456, reference_price=189.98765)
    assert entry.price == 190.12
    assert entry.reference_price == 189.99


def test_get_all_is_a_copy() -> None:
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    snapshot = cache.get_all()
    cache.update("MSFT", 420.0)
    assert list(snapshot) == ["AAPL"]
    assert len(cache) == 2


def test_to_dict_matches_sse_payload_contract() -> None:
    entry = PriceUpdate(
        ticker="AAPL",
        price=190.52,
        previous_price=190.41,
        reference_price=189.97,
        timestamp=1764950400.123,
    )
    assert entry.to_dict() == {
        "ticker": "AAPL",
        "price": 190.52,
        "previous_price": 190.41,
        "reference_price": 189.97,
        "timestamp": 1764950400.123,
        "change": 0.11,
        "change_percent": 0.0578,
        "day_change_percent": 0.2895,
        "direction": "up",
    }


def test_cache_to_dict_maps_every_ticker() -> None:
    cache = PriceCache()
    cache.update("AAPL", 190.0, timestamp=1.0)
    cache.update("MSFT", 420.0, timestamp=2.0)
    payload = cache.to_dict()
    assert set(payload) == {"AAPL", "MSFT"}
    assert payload["MSFT"]["ticker"] == "MSFT"


def test_zero_baselines_do_not_divide_by_zero() -> None:
    entry = PriceUpdate("X", 1.0, 0.0, 0.0, 0.0)
    assert entry.change_percent == 0.0
    assert entry.day_change_percent == 0.0


def test_concurrent_updates_count_every_write() -> None:
    cache = PriceCache()

    def writer(ticker: str) -> None:
        for i in range(500):
            cache.update(ticker, 100.0 + i)

    threads = [threading.Thread(target=writer, args=(t,)) for t in ("A", "B", "C", "D")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert cache.version == 2000
    assert len(cache) == 4
