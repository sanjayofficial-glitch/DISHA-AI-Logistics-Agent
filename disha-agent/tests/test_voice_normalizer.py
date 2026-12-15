"""Domain text normalizer tests — Hinglish/Odia corridors, number words,
freight units, and goods aliases."""
from __future__ import annotations

from app.voice import normalize_freight_transcript


def test_normalize_cities_phonetic():
    t = normalize_freight_transcript("rourke la se ranchi")
    assert "Rourkela" in t
    assert "Ranchi" in t
    assert normalize_freight_transcript("sambal pur") == "Sambalpur"
    assert normalize_freight_transcript("jharsuguda") == "Jharsuguda"
    assert normalize_freight_transcript("angul") == "Angul"
    assert normalize_freight_transcript("paradeep") == "Paradip"


def test_normalize_indic_number_words():
    t = normalize_freight_transcript("bees ton steel")
    assert "20" in t
    assert "bees" not in t
    assert "500" in normalize_freight_transcript("paanch sau rupaye")
    assert "2020" in normalize_freight_transcript("do hazaar bees")


def test_normalize_truck_units():
    assert "12_wheeler" in normalize_freight_transcript("12 chakka")
    assert "10_wheeler" in normalize_freight_transcript("10 chhakka")
    assert "6_wheeler" in normalize_freight_transcript("6 wheeler")
    assert "trailer_40ft" in normalize_freight_transcript("trailer")
    assert normalize_freight_transcript("trailer_40ft") == "trailer_40ft"  # idempotent


def test_normalize_goods_aliases():
    t = normalize_freight_transcript("ispat aur siment")
    assert "steel" in t.lower()
    assert "cement" in t.lower()


def test_normalize_empty_or_none():
    assert normalize_freight_transcript("") == ""
    assert normalize_freight_transcript(None) is None
