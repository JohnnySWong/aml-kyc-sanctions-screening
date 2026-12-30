"""Run: python3 -m pytest tests/  (or python3 tests/test_screening.py)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from screening import normalize, name_similarity, screen, load_watchlist, band

ENTRIES = load_watchlist(str(Path(__file__).parent.parent / "data/sample_watchlist.json"))

def test_normalize_order_accents_suffix():
    assert normalize("PRIGOZHINA, Polina") == normalize("Polina Prigozhina")
    assert normalize("José García") == normalize("GARCIA, Jose")
    assert normalize("Acme Trading Pte. Ltd.") == normalize("ACME TRADING")

def test_exact_and_typo():
    assert name_similarity("Johnny Wong", "WONG, Johnny") == 100
    assert 70 <= name_similarity("Igor Rotenburge", "ROTENBERG, Igor Arkadyevich") < 90

def test_single_common_token_capped():
    assert name_similarity("Li", "LI, Youmin") <= 60

def test_true_match_escalates():
    hits = screen("Polina Prigozhina", "1992-08-15", "Russia", ENTRIES)
    assert hits and hits[0]["risk_score"] >= 90 and "ESCALATE" in hits[0]["band"]

def test_same_name_different_person_clears():
    # Same name as a listed person, but DOB + nationality both differ:
    # identifiers are evidence AGAINST a match, not just missing evidence.
    assert screen("Li Youmin", "1995-03-02", "Singapore", ENTRIES) == []

def test_unrelated_name_clears():
    assert screen("Johnny Wong", "1999-01-01", "Singapore", ENTRIES) == []

def test_bands():
    assert "ESCALATE" in band(95) and "REVIEW" in band(85)
    assert "LOW" in band(75) and "CLEAR" in band(50)

if __name__ == "__main__":
    for name, fn in sorted(dict(globals()).items()):
        if name.startswith("test_"):
            fn(); print("PASS", name)
