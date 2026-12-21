---
name: ig-strategy
description: >-
  Rank the topics the research turned up and pick today's reel - the ones
  beating their own accounts, across the most accounts, that the user has not
  already made. Use after /ig-viral, when the user says "what should I make
  today", "pick a topic", "which of these should I do", "rank these ideas",
  or has a swipe file and no decision.
---

# ig-strategy

The step between research and script. `/ig-viral` says what is working.
`/ig-plan` lays out a week. This one answers the daily question: **of
everything working right now, which one should this account make next?**

One tool lives in this folder and it runs:

```bash
python3 topics.py captured.tsv --themes "pricing, proposals, clients"
```

## The three things a topic needs

| factor | how it is measured | why |
| --- | --- | --- |
| **Evidence** | log of each account's outlier multiple, summed across accounts, only above 1.5x | one account at 40x is an anecdote; three accounts at 5x is a trend |
| **Novelty** | 1 minus the overlap with anything in `log.md` or the hook ledger | a topic you already made competes with your own reel |
| **Fit** | a boost, up to 1.5x, for overlap with the themes the user wants to own | trending and off-brand still loses you the follow |

Score is the product. A topic with zero on any factor is out, which is the
point: a 60x outlier you made last month scores nothing.

## Step 1: get the candidates

Start from the TSV the user filled in for `/ig-viral`. Add one column,
`topic`: a few plain words for what each reel is **about**, not its hook.
"first reels are supposed to flop", not "nobody tells you". Write these
yourself from the hooks and ask the user to correct them, because the
clustering only works if two reels on the same subject get similar words.

If `/ig-viral` has not been run, run it first. Ranking guesses is not
strategy.

## Step 2: run it

```bash
python3 topics.py captured.tsv --themes "the, user's, themes"
```

It reads `~/.claude/instagram/log.md` and `~/.claude/instagram/hooks-ledger.tsv`
on its own. If the user has posted things that are in neither (most people
have, the first time), ask for their last 20 reel topics or first lines and
pass them with `--covered past.txt`. Without that, novelty is blind.

## Step 3: hand back three, recommend one

Show the top three with the evidence behind each, in this shape, then say
which one and why in one sentence. Then **stop and let the user pick**. The
video is theirs to make and they know things the numbers do not: whether
they have a story for it, whether they can film it today.

Flag two things whenever they apply:

- **One-account topics.** Fine to make, not fine to call a trend.
- **Already made.** List what it collided with. A new angle on an old topic is
  legitimate; a new hook on the same video is a repeat.

## Step 4: hand it to the script

Pass the chosen topic to `/ig-reel` with: the topic, the formula id from the
winning reel's hook, the source account for reference, and the last winning
hooks from the ledger (`python3 ../ig-trial/trial.py --history`). That last
part is the loop: what won for this account outranks what won for someone
else's.

## Output

```
TOPICS  ·  6 candidates  ·  checked against 24 past posts

  1.  9.64  first reels are supposed to flop    best 37.5x  2 acct  new 100%
  2.  5.06  pricing your services too low       best  7.8x  1 acct  new 100%
  3.  3.91  follow up email template            best 11.2x  1 acct  new 100%

  ALREADY MADE
      proposal template  ~ "Proposals used to take me five hours"

Make #1. Two accounts hit it independently, it is nowhere in your history,
and you have the story: your first 30 reels averaged 400 views.

Say "script it" and /ig-reel writes three hooks.
```

Nothing is posted or scheduled. This picks; the user decides.
