#!/usr/bin/env python3
"""
topics.py - rank the topics the research turned up by three things at once:
how hard they beat their own accounts, how many different accounts hit them,
and whether the user has already made that video.

The research step finds what is working. This step stops the obvious mistake
that follows, which is making the same video you made three weeks ago because
it is trending again. A topic you have covered is not a topic, it is a repeat,
and a repeat of your own reel competes with your own reel.

Input is the same tab-separated file /ig-viral uses, with one extra column,
`topic`: a few words for what the reel is about, in your words, not the hook.
If there is no topic column, the hook stands in for it, which works less well.

    account   median  views   topic                          hook
    @a        11000   412000  first reels are meant to flop  nobody tells you...
    @c        16000   180000  follow up email template       steal this four line...

Covered topics come from ~/.claude/instagram/log.md (/ig-reel writes it) and
the hook ledger (/ig-trial writes it), plus anything in --covered.

Usage
  python3 topics.py captured.tsv
  python3 topics.py captured.tsv --themes "pricing, proposals, clients"
  python3 topics.py captured.tsv --covered extra-past-topics.txt --top 5
  python3 topics.py captured.tsv --json
"""

import argparse
import json
import math
import os
import re
import sys

LOG = os.path.expanduser("~/.claude/instagram/log.md")
LEDGER = os.path.expanduser("~/.claude/instagram/hooks-ledger.tsv")
WORD_RE = re.compile(r"[a-z0-9$%]+")
STOP = set("""a an the and or but if of to in on at for from by with about as is are
was were be been being it its this that these those i you your my me we our they
their he she his her them us so do does did not no yes how why what when who which
just than then there here can will would should could get got make made one more
most very really all any some every into out up down over under after before
nobody tells thing things way ways""".split())


def tokens(text):
    out = set()
    for w in WORD_RE.findall(text.lower()):
        if w in STOP or len(w) < 3:
            continue
        for suf in ("ing", "es", "s", "ed"):            # crude stem, good enough here
            if w.endswith(suf) and len(w) - len(suf) >= 4:
                w = w[: -len(suf)]
                break
        out.add(w)
    return out


def sim(a, b):
    """Overlap over the smaller set: a short topic inside a long one still matches."""
    if not a or not b:
        return 0.0
    shared = len(a & b)
    if shared < 2 and min(len(a), len(b)) > 1:     # one shared word is a coincidence
        return 0.0
    return shared / min(len(a), len(b))


def num(cell):
    cell = (cell or "").strip().replace(",", "")
    m = re.match(r"^(\d+(?:\.\d+)?)([kKmM]?)x?$", cell)
    if not m:
        return None
    return float(m.group(1)) * {"": 1, "k": 1e3, "m": 1e6}[m.group(2).lower()]


def read_candidates(path):
    raw = sys.stdin.read() if path == "-" else open(path, encoding="utf-8").read()
    lines = [l for l in raw.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    if len(lines) < 2:
        sys.exit("topics.py: need a header line and at least one row")
    head = [c.strip().lower() for c in lines[0].split("\t")]
    if "topic" not in head and "hook" not in head:
        sys.exit("topics.py: the header needs a `topic` (or `hook`) column")
    rows = []
    for line in lines[1:]:
        r = dict(zip(head, [c.strip() for c in line.split("\t")] + [""] * len(head)))
        r["topic"] = r.get("topic") or r.get("hook", "")
        mult = num(r.get("multiple", "") or r.get("outlier", ""))
        if mult is None:
            views, base = num(r.get("views", "")), num(r.get("median", "")) or num(r.get("followers", ""))
            mult = views / base if views and base else None
        r["multiple"] = mult
        if r["topic"]:
            rows.append(r)
    return rows


def read_covered(paths):
    covered = []
    for p in paths:
        if not p or not os.path.exists(p):
            continue
        text = open(p, encoding="utf-8").read()
        if p.endswith(".tsv"):
            lines = text.splitlines()
            cols = lines[0].split("\t") if lines else []
            for l in lines[1:]:
                r = dict(zip(cols, l.split("\t")))
                if r.get("hook"):
                    covered.append((r["hook"], os.path.basename(p)))
        else:
            for l in text.splitlines():
                l = l.strip(" -*#\t")
                if len(tokens(l)) >= 2:
                    covered.append((l, os.path.basename(p)))
    return covered


def cluster(rows):
    """Group rows that are about the same thing, so five accounts on one topic
    count as one strong topic instead of five weak ones."""
    groups = []
    for r in rows:
        t = tokens(r["topic"])
        for g in groups:
            if sim(t, g["tokens"]) >= 0.5:
                g["rows"].append(r)
                g["tokens"] |= t
                break
        else:
            groups.append({"tokens": set(t), "rows": [r]})
    return groups


def score(groups, covered, themes):
    theme_tokens = [tokens(t) for t in themes]
    cov_tokens = [(tokens(c), c, src) for c, src in covered]
    out = []
    for g in groups:
        best_row = max(g["rows"], key=lambda r: r["multiple"] or 0)
        accounts = {r.get("account") or id(r) for r in g["rows"]}
        # evidence: log2 of each account's best multiple, summed across accounts,
        # and only multiples above 1.5x count. A normal day teaches nothing.
        per_acct = {}
        for r in g["rows"]:
            k = r.get("account") or id(r)
            per_acct[k] = max(per_acct.get(k, 0), r["multiple"] or 0)
        evidence = sum(math.log2(m / 1.5) + 1 for m in per_acct.values() if m > 1.5)
        topic_t = tokens(best_row["topic"])
        match, match_src, overlap = None, None, 0.0
        for ct, text, src in cov_tokens:
            s = sim(topic_t, ct)
            if s > overlap:
                overlap, match, match_src = s, text, src
        novelty = 1.0 - overlap
        fit = 1.0
        if theme_tokens:
            fit = 1.0 + 0.5 * max(sim(topic_t, tt) for tt in theme_tokens)
        out.append({
            "topic": best_row["topic"], "hook": best_row.get("hook", ""),
            "accounts": len(accounts), "best_multiple": best_row["multiple"],
            "evidence": round(evidence, 2), "novelty": round(novelty, 2),
            "fit": round(fit, 2), "score": round(evidence * novelty * fit, 2),
            "covered_by": match if overlap >= 0.6 else None, "covered_src": match_src,
            "rows": len(g["rows"]),
        })
    return sorted(out, key=lambda t: -t["score"])


def render(ranked, n_cov, top, out=sys.stdout):
    head = f"TOPICS  ·  {len(ranked)} candidates  ·  checked against {n_cov} past posts"
    print("\n" + head, file=out)
    print("=" * 78, file=out)
    fresh = [t for t in ranked if not t["covered_by"] and t["evidence"] > 0]
    repeats = [t for t in ranked if t["covered_by"]]
    weak = [t for t in ranked if not t["covered_by"] and t["evidence"] == 0]
    print("  RANKED  (score = evidence x novelty x fit)", file=out)
    for i, t in enumerate(fresh[:top], 1):
        mult = f"{t['best_multiple']:.1f}x" if t["best_multiple"] else "?"
        print(f"  {i:>2}. {t['score']:5.2f}  {t['topic'][:40]:<40} best {mult:>6}  "
              f"{t['accounts']} acct  new {t['novelty']:.0%}", file=out)
        if t["hook"] and t["hook"] != t["topic"]:
            print(f"             their hook: \"{t['hook'][:60]}\"", file=out)
    if repeats:
        print("\n  ALREADY MADE  (skip unless you have a new angle, not a new hook)", file=out)
        for t in repeats[:6]:
            print(f"      {t['topic'][:38]:<38} ~ \"{t['covered_by'][:34]}\"", file=out)
    if weak:
        print(f"\n  {len(weak)} topic(s) never beat 1.5x their account. Left out: a normal day "
              "is not a signal.", file=out)
    if fresh and fresh[0]["accounts"] < 2:
        print("\n  The top topic rests on one account. One account is an anecdote. Pick it "
              "if you\n  like it, but do not call it a trend.", file=out)
    print("\n  Pick one. Hand it to /ig-reel with the account's hook as the formula "
          "reference.\n", file=out)


def main():
    ap = argparse.ArgumentParser(description="Rank researched topics you have not covered yet.")
    ap.add_argument("input", nargs="?", default="-", help="captured TSV with a topic column")
    ap.add_argument("--covered", action="append", default=[],
                    help="extra file of past topics or hooks, one per line (repeatable)")
    ap.add_argument("--themes", default="", help="comma-separated themes you want to own")
    ap.add_argument("--log", default=LOG)
    ap.add_argument("--ledger", default=LEDGER)
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    rows = read_candidates(args.input)
    covered = read_covered([args.log, args.ledger] + args.covered)
    themes = [t.strip() for t in args.themes.split(",") if t.strip()]
    ranked = score(cluster(rows), covered, themes)
    if args.json:
        print(json.dumps(ranked, indent=2))
    else:
        render(ranked, len(covered), args.top)


if __name__ == "__main__":
    main()
