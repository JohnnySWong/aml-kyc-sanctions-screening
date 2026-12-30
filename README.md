# 🛡️ Sanctions Name Screening — AML/KYC Portfolio Project

A working name-screening demo built on **public US OFAC SDN data**: fuzzy name
matching, corroborating identifiers (DOB, nationality), transparent risk
scoring, disposition bands and an audit trail. Runs as a static web page
(no backend, no customer data leaves the browser) and as a Python CLI.

> **Why I built this:** I'm transitioning from healthcare operations
> (patient registration & billing, where accuracy under pressure is the job)
> into risk / compliance / AML-KYC operations, and studying FinTech at
> NTU FlexiMasters. I wanted to understand — hands-on, not just from
> articles — how a screening alert is generated, why false positives happen,
> and how an analyst dispositions one defensibly. Built with AI assistance;
> the requirements, test cases, scoring design and validation are mine,
> and I can walk through every rule. See `INTERVIEW_GUIDE.md`.

## Try it

- **Web:** open `index.html` (or the deployed link). Four preset cases:
  true match, same-name-different-person, typo, clear customer.
  You can also load the **full OFAC SDN.csv (19,635 entries)** into the page.
- **CLI (Python 3, stdlib only):**

```bash
python3 screening.py "Polina Prigozhina" --dob 1992-08-15 --nationality Russia
python3 screening.py "Li Youmin" --dob 1995-03-02 --nationality Singapore   # same name, different person -> CLEAR
python3 screening.py --batch data/sample_customers.csv --out results.csv    # batch + audit CSV
python3 screening.py --download-ofac /tmp/sdn.csv                            # full public list
python3 screening.py "Polina Prigozhina" --dob 1992-08-15 --nationality Russia --watchlist /tmp/sdn.csv
python3 tests/test_screening.py
```

## Data

- Source: US Treasury OFAC Specially Designated Nationals (SDN) list,
  public download: https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/SDN.CSV
- Downloaded 30 Dec 2026; list last modified 18 Dec 2026; **19,635 entries**
  (7,603 individuals, entities, vessels, aircraft).
- `data/sample_watchlist.json` is a 150-entry stratified sample across the
  25 largest sanctions programmes, with DOB / nationality / aliases parsed
  from the remarks field, so the demo loads instantly. The full list can be
  loaded in the web UI or used by the CLI directly.
- `data/sample_customers.csv` is fictional test data I designed to cover
  the four cases above.

## Method

1. **Normalisation** — strip accents/punctuation, drop titles and company
   suffixes (Pte, Ltd, LLC…), sort tokens. Watchlists are surname-first
   (`PRIGOZHINA, Polina Evgenyevna`); customer records are not. Without this
   step, exact matching misses obvious hits.
2. **Fuzzy name similarity (0–100)** — blend of Jaro-Winkler on the whole
   name (typo/transliteration tolerant: *Mohamed/Muhammad*, *Rotenburge*),
   token-level fuzzy matching, and token containment (customer record often
   lacks the patronymic/middle name the list carries). A single common token
   (e.g. “Li”) is capped at 60 so it can never create a hit alone.
   Aliases (a.k.a.) are screened too.
3. **Risk score** — name contributes up to **75 points**; identifiers
   corroborate or clear: exact DOB **+15**, DOB year only +5, nationality
   match **+10**, **different DOB −15**, different nationality −5.
   The negative points are the point: a different DOB is *evidence against*
   a true match, which is how same-name false positives are cleared with a
   documented rationale instead of an analyst's gut feel.
4. **Disposition bands** — ≥90 **Escalate** (potential true match; do not
   onboard/pay pending Compliance review) · 80–89 **Review** · 70–79
   **Low review** · <70 **Clear**. Every screening — including clears — is
   written to an audit log (time, customer, list version, threshold, score,
   disposition) and exportable as CSV.

## Results on my test cases

| Case | Input | Score | Decision |
|---|---|---|---|
| True match | Polina Prigozhina, DOB 1992-08-15, Russia | **91.2** | Escalate |
| Same name, different person | Li Youmin, DOB 1995-03-02, Singapore (listed: b.1973, China) | below 70 | Clear |
| Typo | Igor **Rotenburge**, DOB 1973-05-09, Russia | **80.1** | Review |
| Clear | Johnny Wong, Singapore | below 70 | Clear |

Against the full 19,635-entry list the CLI screens one name in ~2 seconds.

## False positives — the real operational problem

Most screening alerts in a bank are false positives: common names
(Li, Wong, Mohamed, Kumar), transliteration variants, missing middle names,
and thin list data (year-only DOB). Each alert costs analyst time and delays
legitimate customers; lowering the threshold catches more true matches but
multiplies alert volume. This project handles it three ways: (1) identifiers
subtract points, not just add; (2) single-token and common-token matches are
capped; (3) every disposition needs a reason code, so cleared alerts are
auditable and repeat false positives can be measured and tuned against.
What I would add next: a common-name frequency table, phonetic matching
(Soundex/Metaphone) for transliteration, date-of-birth partial-match rules,
and back-testing thresholds against labelled historical alerts.

## Limitations (what production does differently)

- One list only. Banks screen OFAC + UN + EU + MAS + internal lists, plus
  PEP and adverse-media databases, at onboarding **and** on list updates /
  periodically for existing customers.
- No maker-checker workflow, case management, regulatory reporting
  (e.g. MAS requirements), or record-retention controls — the audit CSV is
  a miniature of that idea.
- Linear scan (~2 s/name on the full list). Production engines index/block
  by token and phonetics, and screen payments in near-real time.
- Thresholds here are reasoned, not back-tested on labelled data; in
  production, threshold changes go through model governance and QA sampling
  of cleared alerts.

## Files

| File | What |
|---|---|
| `index.html` | Self-contained web demo (sample data embedded) |
| `screening.py` | Same logic as a CLI; batch mode + full-list support |
| `data/sample_watchlist.json` | 150-entry OFAC SDN sample with source metadata |
| `data/sample_customers.csv` | Fictional test customers (4 cases) |
| `tests/test_screening.py` | 7 tests: normalisation, typo, caps, escalate/clear |
| `INTERVIEW_GUIDE.md` | How I explain this project in an interview |
