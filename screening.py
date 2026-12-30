#!/usr/bin/env python3
"""
Sanctions name-screening demo (AML/KYC portfolio project).

Stdlib only. Screens a customer name (+ optional DOB / nationality)
against a watchlist, using:
  1. normalisation (accents, punctuation, token order, entity suffixes)
  2. fuzzy name similarity (Jaro-Winkler + token containment)
  3. a transparent risk score that adds corroborating identifiers
     (DOB, nationality) on top of the name score
  4. disposition bands that route hits to clear / review / escalate

This is a learning/portfolio tool, NOT a production screening system.
A real bank uses vendor lists (OFAC, UN, EU, MAS, PEP/adverse media),
tuned thresholds, maker-checker review and full audit retention.

Usage:
  python3 screening.py "Polina Prigozhina" --dob 1992-08-15 --nationality Russia
  python3 screening.py --batch data/sample_customers.csv --out results.csv
  python3 screening.py --download-ofac /tmp/sdn.csv   # full public OFAC SDN list
  python3 screening.py "Li Youmin" --watchlist /tmp/sdn.csv
"""
import argparse, csv, json, re, sys, unicodedata, urllib.request
from datetime import datetime
from pathlib import Path

OFAC_URL = "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/SDN.CSV"
ENTITY_SUFFIXES = {"ltd", "limited", "llc", "inc", "corp", "corporation", "co",
                   "company", "pte", "sdn", "bhd", "gmbh", "sa", "bv", "plc", "ooo", "zao", "oao"}
TITLES = {"mr", "mrs", "ms", "dr", "shaykh", "sheikh", "haji", "hajji"}

# ---------- normalisation ----------
def normalize(name: str) -> str:
    """Lowercase, strip accents/punctuation/titles/entity suffixes, sort tokens.

    Token sorting makes 'PRIGOZHINA, Polina' == 'Polina Prigozhina', which is
    how watchlists (surname-first) meet customer records (given-name-first).
    """
    s = unicodedata.normalize("NFKD", name or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    tokens = [t for t in s.split() if t not in ENTITY_SUFFIXES and t not in TITLES]
    return " ".join(sorted(tokens))

def tokens(name: str):
    return set(normalize(name).split())

# ---------- fuzzy similarity ----------
def jaro(s1: str, s2: str) -> float:
    if s1 == s2:
        return 1.0
    if not s1 or not s2:
        return 0.0
    match_dist = max(len(s1), len(s2)) // 2 - 1
    s2_used = [False] * len(s2)
    matches, transpositions, k = 0, 0, 0
    s1_matched = []
    for i, c in enumerate(s1):
        lo, hi = max(0, i - match_dist), min(len(s2), i + match_dist + 1)
        for j in range(lo, hi):
            if not s2_used[j] and s2[j] == c:
                s2_used[j] = True
                matches += 1
                s1_matched.append(c)
                break
    if matches == 0:
        return 0.0
    s2_matched = [s2[j] for j in range(len(s2)) if s2_used[j]]
    transpositions = sum(a != b for a, b in zip(s1_matched, s2_matched)) // 2
    return (matches / len(s1) + matches / len(s2) +
            (matches - transpositions) / matches) / 3

def jaro_winkler(s1: str, s2: str, prefix_weight: float = 0.1) -> float:
    j = jaro(s1, s2)
    prefix = 0
    for a, b in zip(s1, s2):
        if a == b and prefix < 4:
            prefix += 1
        else:
            break
    return j + prefix * prefix_weight * (1 - j)

def name_similarity(query: str, candidate: str) -> float:
    """0-100. Combines whole-string JW with token-level evidence so that
    one shared common token (e.g. 'li') cannot produce a high score alone."""
    q, c = normalize(query), normalize(candidate)
    if not q or not c:
        return 0.0
    if q == c:
        return 100.0
    whole = jaro_winkler(q.replace(" ", ""), c.replace(" ", ""))
    qt, ct = set(q.split()), set(c.split())
    # Query tokens fully contained in the entry (e.g. customer record has no
    # patronymic/middle name that the watchlist carries) is strong evidence.
    containment = len(qt & ct) / min(len(qt), len(ct)) if qt and ct else 0
    # best token-to-token fuzzy match, averaged over query tokens
    token_fuzzy = sum(max(jaro_winkler(t, u) for u in ct) for t in qt) / len(qt)
    score = 0.40 * whole + 0.35 * token_fuzzy + 0.25 * containment
    if len(qt) == 1:
        score = min(score, 0.60)  # a single common token can never be a hit alone
    return round(min(score, 0.99) * 100, 1)  # only exact normalised match = 100

# ---------- corroborating identifiers ----------
def parse_dob(value: str):
    value = (value or "").strip()
    for fmt in ("%Y-%m-%d", "%d %b %Y", "%d %B %Y", "%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None

def dob_points(query_dob: str, entry_dob: str):
    """Returns (points, note). Exact DOB is strong corroboration; a clearly
    different DOB is evidence AGAINST a true match (false-positive reducer)."""
    q, e = parse_dob(query_dob), parse_dob(entry_dob)
    if not q or not e:
        return 0, "DOB not compared (missing on one side)"
    if q == e:
        return 15, "DOB exact match (+15)"
    if q.year == e.year:
        return 5, "DOB year matches only (+5)"
    return -15, "DOB differs (-15): evidence against true match"

def nationality_points(query_nat: str, entry_nat: str):
    q, e = normalize(query_nat), normalize(entry_nat)
    if not q or not e:
        return 0, "Nationality not compared (missing on one side)"
    if q == e or q in e or e in q:
        return 10, "Nationality match (+10)"
    return -5, "Nationality differs (-5)"

def band(score: float) -> str:
    if score >= 90:
        return "ESCALATE - potential true match, do not onboard/pay pending review"
    if score >= 80:
        return "REVIEW - analyst must disposition with documented rationale"
    if score >= 70:
        return "LOW REVIEW - likely false positive, still record disposition"
    return "CLEAR - below review threshold"

# ---------- watchlist loading ----------
def load_watchlist(path: str):
    p = Path(path)
    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text(encoding="utf-8"))
        return data["entries"] if isinstance(data, dict) else data
    # OFAC SDN.CSV has no header: ent_num,name,type,program,...,remarks
    entries = []
    with p.open(newline="", encoding="utf-8", errors="replace") as f:
        for r in csv.reader(f):
            if len(r) < 12:
                continue
            rem = r[11]
            dob = re.search(r"DOB (\d{1,2} [A-Z][a-z]{2} \d{4}|\d{4})", rem)
            nat = re.search(r"nationality ([^;]+)", rem)
            entries.append({
                "id": r[0].strip(), "name": r[1].strip(),
                "type": "" if r[2].strip() == "-0-" else r[2].strip(),
                "program": r[3].strip(),
                "dob": dob.group(1) if dob else "",
                "nationality": nat.group(1).strip() if nat else "",
                "aliases": re.findall(r"a\.k\.a\. '([^']+)'", rem)[:5],
            })
    return entries

def screen(name, dob="", nationality="", entries=None, threshold=70, top=5):
    results = []
    for e in entries or []:
        names = [e["name"]] + list(e.get("aliases") or [])
        best_name, best_score = max(((n, name_similarity(name, n)) for n in names),
                                    key=lambda x: x[1])
        if best_score < 50:  # pre-filter: identifiers alone never create a hit
            continue
        dp, dnote = dob_points(dob, e.get("dob", ""))
        np_, nnote = nationality_points(nationality, e.get("nationality", ""))
        # name contributes up to 75 points; identifiers corroborate or clear
        total = round(best_score * 0.75 + dp + np_, 1)
        total = max(0.0, min(100.0, total))
        if total >= threshold:
            results.append({**e, "matched_name": best_name,
                            "name_score": best_score, "risk_score": total,
                            "band": band(total), "reasons": [dnote, nnote]})
    return sorted(results, key=lambda r: -r["risk_score"])[:top]

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[2])
    ap.add_argument("name", nargs="?", help="customer name to screen")
    ap.add_argument("--dob", default="", help="YYYY-MM-DD")
    ap.add_argument("--nationality", default="")
    ap.add_argument("--watchlist", default=str(Path(__file__).parent / "data/sample_watchlist.json"))
    ap.add_argument("--threshold", type=float, default=70)
    ap.add_argument("--batch", help="CSV with name,dob,nationality columns")
    ap.add_argument("--out", help="write batch results to this CSV")
    ap.add_argument("--download-ofac", metavar="PATH", help="download full public OFAC SDN list")
    args = ap.parse_args(argv)

    if args.download_ofac:
        urllib.request.urlretrieve(OFAC_URL, args.download_ofac)
        print(f"Downloaded OFAC SDN list to {args.download_ofac}")
        return 0

    entries = load_watchlist(args.watchlist)
    print(f"Watchlist: {args.watchlist} ({len(entries)} entries) | threshold {args.threshold}")

    if args.batch:
        rows = list(csv.DictReader(open(args.batch, newline="", encoding="utf-8")))
        out_rows = []
        for row in rows:
            hits = screen(row["name"], row.get("dob", ""), row.get("nationality", ""),
                          entries, args.threshold)
            top = hits[0] if hits else None
            out_rows.append({
                "customer": row["name"], "dob": row.get("dob", ""),
                "nationality": row.get("nationality", ""),
                "decision": top["band"] if top else band(0),
                "risk_score": top["risk_score"] if top else "",
                "matched_entry": top["name"] if top else "",
                "program": top["program"] if top else "",
                "screened_at": datetime.now().isoformat(timespec="seconds"),
            })
            print(f"{row['name']:<28} {out_rows[-1]['decision']}")
        if args.out:
            with open(args.out, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(out_rows[0])); w.writeheader(); w.writerows(out_rows)
            print(f"Wrote {args.out} (audit trail: who, when, score, matched entry)")
        return 0

    if not args.name:
        ap.print_help(); return 2
    hits = screen(args.name, args.dob, args.nationality, entries, args.threshold)
    if not hits:
        print(f"CLEAR: no entry at/above {args.threshold} for '{args.name}'. "
              "Record the screening (list version, time, threshold) anyway.")
        return 0
    for h in hits:
        print(f"\n{h['risk_score']:>5}  {h['band']}")
        print(f"       matched: {h['matched_name']}  (entry {h['id']}, {h['program']})")
        print(f"       name score {h['name_score']} x0.75 | " + " | ".join(h["reasons"]))
    return 0

if __name__ == "__main__":
    sys.exit(main())
