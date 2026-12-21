---
name: ig-loop
description: >-
  Run the daily content loop end to end - research what is outperforming,
  rank the topics not yet covered, write three hooks, cut one recording into
  five edits, test them as Trial Reels, pick the winner at 24 hours, and feed
  the winning hook back into the next script. Use when the user says "run my
  content loop", "daily workflow", "what's today's reel", "start the
  pipeline", or wants the whole research-to-test cycle instead of one step.
---

# ig-loop

The conductor. Every other skill in the pack is one stage; this runs them in
order and carries the output of each into the next. It does no work of its
own that another skill does better.

```
  research        strategy         script         record        edit           test          read
 /ig-viral  ->  /ig-strategy  ->  /ig-reel  ->  (the user)  ->  /ig-edit  ->  (the user)  ->  /ig-trial
     ^                                ^                                                          |
     |                                +-------------- winning hook, via the ledger --------------+
     +------------------------------------- tested topics, via the ledger -----------------------+
```

The loop is the point. Any one stage is a decent tool. The cycle is what makes
the account get better at its own hooks every week, because each test writes
down what won and the next script reads it.

## Where things live

Every stage reads and writes the same folder, so it works across sessions:

| file | written by | read by |
| --- | --- | --- |
| `~/.claude/instagram/voice.md` | the user, once | everything |
| `~/.claude/instagram/swipe.md` | `/ig-viral` | `/ig-strategy`, `/ig-reel`, `/ig-plan` |
| `~/.claude/instagram/log.md` | `/ig-reel` on "yes" | `/ig-strategy`, `/ig-audit`, `/ig-plan` |
| `~/.claude/instagram/hooks-ledger.tsv` | `/ig-trial --log` | `/ig-reel`, `/ig-strategy` |

Before starting, check which exist and say what is missing. No `voice.md`
means stop and do that first; everything downstream sounds wrong without it.

## A day, in order

Find where the user is in the cycle first. If a test from yesterday is waiting
to be read, **read it before starting a new one**: today's script should
know yesterday's result.

**0. Yesterday's test, if any.** Run `/ig-trial` on it. Log the result.

**1. Research.** `/ig-viral`. A full pass is monthly; on a daily run, refresh
only: re-check the 6 to 12 accounts for reels posted since last time, add rows
to the same TSV, re-run `swipe.py`. Ten minutes, at human speed, with the user
in their own browser. Never automate this into a crawler.

**2. Strategy.** `/ig-strategy` on the refreshed TSV. Show three, recommend one,
**wait for the user to pick**.

**3. Script.** `/ig-reel` on the chosen topic, with the formula from the source
reel and the ledger's last winning hooks passed in. Three hooks, scored; the
script on the body; everything through `/ig-human`. Wait for "yes".

**4. Record.** The user's job. Remind them of the recording rule from
`/ig-edit`: three hooks back to back, then the body, one take, a beat between
hooks.

**5. Edit.** `/ig-edit` on their transcript and video. Five cuts, one variable
each. Then `/ig-caption` once, for all five.

**6. Test.** The user posts all five as Trial Reels in the same hour. Remind
them of the four setup rules in `/ig-trial`.

**7. Tomorrow, step 0.**

## Gates that are never skipped

- **The user picks the topic.** Step 2 recommends; it does not decide.
- **The user approves the script** before they record it.
- **The user posts.** Nothing in this loop posts, schedules, uploads, follows,
  likes or messages. There is no Instagram API a skill can use to post on a
  personal setup, and browser automation for it violates Instagram's Terms and
  gets accounts restricted. Every stage ends in a file or a block the user
  acts on.
- **A TIE is reported as a TIE.** The loop only learns if the record is
  honest.

## When the loop is not the right tool

- Fewer than about 3,000 followers and trials stuck under 300 views: tests will
  mostly read TOO EARLY. Run step 0 at 48 hours, or test two cuts instead of
  five so each gets more views.
- No time to record five-cut takes: run steps 1 to 3 and post one reel. The
  ledger only fills from tests, but the research and strategy still beat
  guessing.
- Monthly, step back and run `/ig-audit` on everything posted. The loop
  optimises hooks; the audit catches when the topics themselves are wrong.

## Output, at the start of a run

```
LOOP  ·  Mon Dec 21

  voice.md       ok
  swipe.md       refreshed 6 days ago   -> refresh today
  ledger         7 tests, last: proposals-1218 (LEAN, #5 Time Collapse)
  waiting        trial "pricing-1220" posted 26h ago -> read it first

Paste yesterday's trial numbers and I will read them, then we refresh
research.
```
