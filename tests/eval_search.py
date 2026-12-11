#!/usr/bin/env python3
"""Measure the search on the example canon.

The questions in tests/golden-kestrel.jsonl were written by a separate session that read
only the notes and never saw the search code, so the search is not graded on questions
its author had in mind. Three kinds:
  direct      the question uses the topic's usual words
  paraphrase  the question describes the situation without the note's distinctive terms
  none        nothing in the canon answers it

Prints hit@1, hit@5 and full recall@5 per kind, and lists every miss. Exits 1 if a
number falls under its floor in FLOORS: the floors are the measured values of the
version that set them, minus a margin, so a change that makes search worse goes red.

Run:  python3 tests/eval_search.py [--misses]
"""
import datetime, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import ocb_mcp  # noqa: E402

# Measured on 2026-12-11 (v0.1.0): direct 85 / 100, paraphrase 70 / 90. Each floor is that
# value minus one or two questions, so noise from a reworded note does not go red but a
# real regression does.
FLOORS = {"direct": {"hit1": 75.0, "hit5": 95.0}, "paraphrase": {"hit1": 60.0, "hit5": 80.0}}


def main():
    canon = ocb_mcp.Canon(os.path.join(ROOT, "example"), datetime.date(2026, 10, 6))
    with open(os.path.join(ROOT, "tests", "golden-kestrel.jsonl"), encoding="utf-8") as f:
        rows = [json.loads(l) for l in f if l.strip()]
    stats, misses, none_top = {}, [], []
    for row in rows:
        hits = canon.search([row["q"]], limit=5)
        ids = [n["id"] for n, _ in hits]
        if row["kind"] == "none":
            none_top.append((hits[0][1] if hits else 0.0, row["q"], ids[:1]))
            continue
        s = stats.setdefault(row["kind"], {"n": 0, "hit1": 0, "hit5": 0, "all5": 0})
        want = set(row["answers"])
        s["n"] += 1
        s["hit1"] += bool(ids[:1] and ids[0] in want)
        s["hit5"] += bool(want & set(ids))
        s["all5"] += want <= set(ids)
        if not want & set(ids):
            misses.append((row["kind"], row["q"], sorted(want), ids))
    red = False
    print(f"search eval · {len(canon.notes)} notes · {len(rows)} questions\n")
    print(f"  {'kind':11} {'n':>3} {'hit@1':>7} {'hit@5':>7} {'all@5':>7}")
    for kind in ("direct", "paraphrase"):
        s = stats.get(kind)
        if not s:
            continue
        pct = {k: round(100 * s[k] / s["n"], 1) for k in ("hit1", "hit5", "all5")}
        print(f"  {kind:11} {s['n']:>3} {pct['hit1']:>6}% {pct['hit5']:>6}% {pct['all5']:>6}%")
        for k, floor in FLOORS.get(kind, {}).items():
            if pct[k] < floor:
                red = True
                print(f"      RED: {k} {pct[k]} % is under the floor of {floor} %")
    if none_top:
        answered = [r for r in none_top if r[2]]
        print(f"\n  none: {len(answered)} of {len(none_top)} questions with no answer in the canon "
              "still get results back.")
        print("  The search ranks by words and cannot tell 'nothing here' on its own; "
              "top scores: " + ", ".join(f"{r[0]:.1f}" for r in sorted(none_top, reverse=True)))
    if "--misses" in sys.argv or red:
        print("\nmisses (no right note in the top 5):")
        for kind, q, want, got in misses:
            print(f"  [{kind}] {q}\n      wanted {want}\n      got    {got}")
    else:
        print(f"\n  {len(misses)} misses; --misses lists them.")
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main())
