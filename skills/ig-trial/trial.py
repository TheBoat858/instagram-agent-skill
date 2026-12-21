#!/usr/bin/env python3
"""
trial.py - read the numbers from a set of Trial Reels after 24 hours, pick the
winner only if the numbers can actually tell them apart, and write the result
to the hook ledger that /ig-reel and /ig-strategy read next time.

The trap this script exists to avoid: five trial reels at 400 to 900 views
each will always have a "best" one. Most days the gap between first and second
is noise. So it tests the gap before it names a winner, and says TIE when it
is a tie. A tie is a result: it means the hook was not the variable that
mattered, and the next test should change something else.

Input is a tab-separated file, one variant per row, header line required.
Only `variant` and `views` are mandatory. Fill in whatever Insights shows you:

    variant  hook                                   views  skip_rate  avg_watch  length  shares  saves  follows
    A        Proposals used to take me five hours.  812    41         9.8        31      14      22     3
    B        I billed four hours a week for this.   774    52         7.1        31      6       9      1

skip_rate   % of viewers who swiped away in the first 3 seconds (Insights
            calls it "skip rate"). The hook's own grade. Primary metric.
avg_watch   average watch time in seconds. Needs `length` to become a %.
shares      sends. The strongest single signal a viewer can give.

Usage
  python3 trial.py results.tsv
  python3 trial.py results.tsv --log --test-id proposals-0921
  python3 trial.py --history              # formula win/loss record so far
  python3 trial.py results.tsv --json
"""

import argparse
import datetime as dt
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.join(HERE, "..", "ig-reel", "hooks.json")
LEDGER = os.path.expanduser("~/.claude/instagram/hooks-ledger.tsv")
LEDGER_COLS = ["date", "test_id", "variant", "result", "formula_id", "formula",
               "views", "hold3", "watch_pct", "sends_per_1k", "hook"]
NUM_COLS = {"views", "skip_rate", "avg_watch", "length", "shares", "saves",
            "likes", "comments", "follows", "watch_pct", "hold3"}
ALIASES = {"skip": "skip_rate", "skip%": "skip_rate", "skip_rate_%": "skip_rate",
           "avg_watch_time": "avg_watch", "average_watch_time": "avg_watch",
           "watch_time": "avg_watch", "sends": "shares", "plays": "views",
           "duration": "length", "len": "length", "name": "variant", "id": "variant"}


# ---------------------------------------------------------------- input

def num(cell):
    cell = (cell or "").strip().replace(",", "").rstrip("%s")
    if not cell:
        return None
    m = re.match(r"^(\d+(?:\.\d+)?)([km]?)$", cell.lower())
    if not m:
        return None
    return float(m.group(1)) * {"": 1, "k": 1e3, "m": 1e6}[m.group(2)]


def read_rows(path):
    raw = sys.stdin.read() if path == "-" else open(path, encoding="utf-8").read()
    lines = [l for l in raw.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    if len(lines) < 2:
        sys.exit("trial.py: need a header line and at least two variants")
    head = [c.strip().lower().replace(" ", "_") for c in lines[0].split("\t")]
    head = [ALIASES.get(h, h) for h in head]
    if "views" not in head:
        sys.exit("trial.py: the header needs a `views` column (tab-separated)")
    rows = []
    for i, line in enumerate(lines[1:]):
        cells = line.split("\t") + [""] * len(head)
        r = {}
        for col, cell in zip(head, cells):
            r[col] = num(cell) if col in NUM_COLS else cell.strip()
        r["variant"] = r.get("variant") or chr(ord("A") + i)
        r["hook"] = r.get("hook", "")
        if not r.get("views"):
            sys.exit(f"trial.py: variant {r['variant']} has no views")
        rows.append(r)
    return rows


def load_formulas(path):
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception:
        return []
    by_id = {h["id"]: h for h in d["hooks"]}
    order = d.get("classify_order") or sorted(by_id)
    return [(i, by_id[i]["name"], re.compile(by_id[i]["match"], re.I))
            for i in order if i in by_id]


def classify(hook, formulas):
    for fid, name, pat in formulas:
        if hook and pat.search(hook):
            return fid, name
    return "", "unclassified"


# ---------------------------------------------------------------- stats

def two_prop_z(k1, n1, k2, n2):
    """z for the difference of two proportions, pooled. 0 if undefined."""
    if not n1 or not n2:
        return 0.0
    p = (k1 + k2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    return 0.0 if se == 0 else (k1 / n1 - k2 / n2) / se


def derive(r):
    v = r["views"]
    if r.get("hold3") is None and r.get("skip_rate") is not None:
        r["hold3"] = 100 - r["skip_rate"]
    if r.get("watch_pct") is None and r.get("avg_watch") and r.get("length"):
        r["watch_pct"] = min(100.0, 100 * r["avg_watch"] / r["length"])
    r["sends_per_1k"] = 1000 * r["shares"] / v if r.get("shares") is not None else None
    r["saves_per_1k"] = 1000 * r["saves"] / v if r.get("saves") is not None else None
    r["follows_per_1k"] = 1000 * r["follows"] / v if r.get("follows") is not None else None
    return r


def verdict_from_z(z):
    if z >= 1.96:
        return "CLEAR"
    if z >= 1.0:
        return "LEAN"
    return "TIE"


def analyse(rows, min_views):
    rows = [derive(r) for r in rows]
    have = lambda key: all(r.get(key) is not None for r in rows)
    if have("hold3"):
        primary, kind = "hold3", "proportion"
    elif have("watch_pct"):
        primary, kind = "watch_pct", "no-variance"
    elif have("sends_per_1k"):
        primary, kind = "sends_per_1k", "count"
    else:
        sys.exit("trial.py: need skip_rate, avg_watch+length, or shares for every variant")

    ranked = sorted(rows, key=lambda r: -r[primary])
    lead, second = ranked[0], ranked[1]
    early = [r["variant"] for r in rows if r["views"] < min_views]

    if kind == "proportion":
        z = two_prop_z(lead["hold3"] / 100 * lead["views"], lead["views"],
                       second["hold3"] / 100 * second["views"], second["views"])
        verdict = verdict_from_z(z)
    elif kind == "count":
        z = two_prop_z(lead["shares"], lead["views"], second["shares"], second["views"])
        verdict = verdict_from_z(z)
    else:
        # Insights gives a mean watch time with no spread, so there is no honest
        # test. A big relative gap can lean; it can never be called clear.
        z = None
        gap = (lead[primary] - second[primary]) / max(second[primary], 1e-9)
        verdict = "LEAN" if gap >= 0.15 else "TIE"
    if early:
        verdict = "TOO EARLY"

    # Does the send signal agree with the hook signal?
    conflict = None
    if primary != "sends_per_1k" and have("shares"):
        by_sends = sorted(rows, key=lambda r: -r["shares"] / r["views"])
        s1, s2 = by_sends[0], by_sends[1]
        zs = two_prop_z(s1["shares"], s1["views"], s2["shares"], s2["views"])
        if s1["variant"] != lead["variant"] and zs >= 1.96:
            conflict = (f"{s1['variant']} earned clearly more sends per view "
                        f"({s1['sends_per_1k']:.1f}/1k) than anything else. "
                        f"{lead['variant']} held the open better, {s1['variant']} "
                        "made people pass it on. Post the one that matches the goal: "
                        "reach today, or reach that compounds.")

    return {"primary": primary, "kind": kind, "z": z, "verdict": verdict,
            "ranked": ranked, "lead": lead, "second": second,
            "early": early, "conflict": conflict, "min_views": min_views}


# ---------------------------------------------------------------- output

LABEL = {"hold3": "hold at 3s", "watch_pct": "avg watch %", "sends_per_1k": "sends per 1k"}


def fmt(v, unit=""):
    return "   -" if v is None else f"{v:5.1f}{unit}"


def render(a, out=sys.stdout):
    n = len(a["ranked"])
    total = int(sum(r["views"] for r in a["ranked"]))
    head = f"TRIAL  ·  {n} variants  ·  {total:,} views  ·  ranked by {LABEL[a['primary']]}"
    print("\n" + head, file=out)
    print("=" * max(len(head), 78), file=out)
    print(f"  {'':2} {'var':<4} {'views':>7} {'hold@3s':>8} {'watch%':>7} "
          f"{'sends/1k':>9} {'saves/1k':>9}  hook", file=out)
    for i, r in enumerate(a["ranked"]):
        mark = "->" if i == 0 and a["verdict"] in ("CLEAR", "LEAN") else "  "
        print(f"  {mark} {r['variant']:<4} {int(r['views']):>7,} {fmt(r.get('hold3'), '%'):>8} "
              f"{fmt(r.get('watch_pct'), '%'):>7} {fmt(r.get('sends_per_1k')):>9} "
              f"{fmt(r.get('saves_per_1k')):>9}  {r['hook'][:40]}", file=out)
    print("-" * max(len(head), 78), file=out)
    lead, second = a["lead"], a["second"]
    ztxt = f"z = {a['z']:.2f}" if a["z"] is not None else "no variance available, gap only"
    print(f"  VERDICT  {a['verdict']}   {lead['variant']} vs {second['variant']} on "
          f"{LABEL[a['primary']]}  ({ztxt})", file=out)
    if a["verdict"] == "TOO EARLY":
        print(f"  Under {a['min_views']} views on: {', '.join(a['early'])}. "
              "Read it again after 24h, or 48h if the account is small.", file=out)
    elif a["verdict"] == "CLEAR":
        print(f"  {lead['variant']} wins and it is not noise. Share it to followers "
              "and log the hook.", file=out)
    elif a["verdict"] == "LEAN":
        print(f"  {lead['variant']} is probably better, not proven. Fine to post it. "
              "Log it as a lean, not a win.", file=out)
    else:
        print("  The hooks did not separate. That is a finding: the open was not "
              "the variable.\n  Next test changes the first frame, the length, or "
              "the topic instead.", file=out)
    if a["primary"] != "hold3":
        print("  No skip rate given, so this is not a clean hook test. Add skip_rate "
              "next time.", file=out)
    if a["conflict"]:
        print("  CONFLICT  " + a["conflict"], file=out)
    print("\n  First-vs-second only, five variants: one in twenty 'clear' calls will "
          "still be luck.\n  The ledger is what fixes that. A formula that wins three "
          "tests is real.\n", file=out)


def results_for_ledger(a):
    lead = a["lead"]["variant"]
    out = []
    for r in a["ranked"]:
        if a["verdict"] == "CLEAR":
            res = "won" if r["variant"] == lead else "lost"
        elif a["verdict"] == "LEAN":
            res = "lean" if r["variant"] == lead else "tie"
        else:
            res = "tie"
        out.append((r, res))
    return out


def write_ledger(a, path, test_id, formulas):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    new = not os.path.exists(path)
    today = dt.date.today().isoformat()
    with open(path, "a", encoding="utf-8") as f:
        if new:
            f.write("\t".join(LEDGER_COLS) + "\n")
        for r, res in results_for_ledger(a):
            fid, fname = classify(r["hook"], formulas)
            row = [today, test_id, r["variant"], res, str(fid), fname,
                   str(int(r["views"])),
                   "" if r.get("hold3") is None else f"{r['hold3']:.1f}",
                   "" if r.get("watch_pct") is None else f"{r['watch_pct']:.1f}",
                   "" if r.get("sends_per_1k") is None else f"{r['sends_per_1k']:.2f}",
                   r["hook"].replace("\t", " ")]
            f.write("\t".join(row) + "\n")
    return path


def history(path, out=sys.stdout):
    if not os.path.exists(path):
        print(f"No ledger yet at {path}. Run a trial with --log first.", file=out)
        return
    lines = open(path, encoding="utf-8").read().splitlines()
    cols = lines[0].split("\t")
    rows = [dict(zip(cols, l.split("\t"))) for l in lines[1:] if l.strip()]
    tests = {r["test_id"] for r in rows}
    rec = {}
    for r in rows:
        k = r["formula"] or "unclassified"
        rec.setdefault(k, {"won": 0, "lean": 0, "lost": 0, "tie": 0, "id": r["formula_id"]})
        rec[k][r["result"]] = rec[k].get(r["result"], 0) + 1
    head = f"HOOK LEDGER  ·  {len(tests)} tests  ·  {len(rows)} variants"
    print("\n" + head + "\n" + "=" * 78, file=out)
    print(f"  {'formula':<26} {'won':>4} {'lean':>5} {'tie':>4} {'lost':>5}   read", file=out)

    def score(item):
        v = item[1]
        return -(v["won"] * 2 + v["lean"] - v["lost"] * 2)
    for name, v in sorted(rec.items(), key=score):
        played = v["won"] + v["lean"] + v["lost"] + v["tie"]
        if v["won"] >= 3:
            read = "proven for this account. Default to it."
        elif v["lost"] >= 2 and v["won"] == 0:
            read = "lost twice, never won. Stop testing it."
        elif played < 3:
            read = "too few tests to say."
        else:
            read = "mixed."
        fid = f"#{v['id']}" if v["id"] else "-"
        print(f"  {fid:<4}{name[:22]:<22} {v['won']:>4} {v['lean']:>5} {v['tie']:>4} "
              f"{v['lost']:>5}   {read}", file=out)
    wins = [r for r in rows if r["result"] in ("won", "lean")][-5:]
    if wins:
        print("\n  LAST WINNING HOOKS (feed these to /ig-reel)", file=out)
        for r in reversed(wins):
            print(f"    {r['date']}  {r['result']:<4}  \"{r['hook'][:70]}\"", file=out)
    print("", file=out)


def main():
    ap = argparse.ArgumentParser(description="Pick the winner of a Trial Reels test, honestly.")
    ap.add_argument("input", nargs="?", default="-", help="results TSV, or - for stdin")
    ap.add_argument("--min-views", type=int, default=300,
                    help="below this on any variant the verdict is TOO EARLY (default 300)")
    ap.add_argument("--log", action="store_true", help="append the result to the hook ledger")
    ap.add_argument("--test-id", help="name for this test in the ledger (default: today)")
    ap.add_argument("--ledger", default=LEDGER)
    ap.add_argument("--hooks", default=HOOKS, help="path to ig-reel/hooks.json")
    ap.add_argument("--history", action="store_true", help="print the ledger summary and exit")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.history:
        history(args.ledger)
        return
    a = analyse(read_rows(args.input), args.min_views)
    if args.json:
        print(json.dumps({k: v for k, v in a.items() if k not in ("lead", "second")},
                         indent=2, default=str))
    else:
        render(a)
    if args.log:
        if a["verdict"] == "TOO EARLY":
            print("Not logged: too early to call. Run it again later with --log.")
            return
        path = write_ledger(a, args.ledger, args.test_id or dt.date.today().isoformat(),
                            load_formulas(args.hooks))
        print(f"Logged to {path}")


if __name__ == "__main__":
    main()
