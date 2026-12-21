---
name: ig-trial
description: >-
  Run an A/B test with Instagram Trial Reels - set up the five cuts so the
  result is readable, then after 24 hours pick the winner only if the numbers
  can actually separate them, and log the winning hook so the next script
  starts from it. Use when the user says "trial reels", "test these hooks",
  "which version won", "A/B test", "here are my trial results", or pastes
  insights for several versions of one reel.
---

# ig-trial

The analytics step, narrowed to one question: **of these cuts, which opening
did this account's audience actually prefer, and is that a real difference?**

One tool lives in this folder and it runs:

```bash
python3 trial.py results.tsv --log --test-id proposals-1221
python3 trial.py --history
```

## What Trial Reels are

A Trial Reel is shown to people who do not follow the account first, not to
followers. Then the user decides whether to share it to followers, or lets it
share itself if it does well. That makes it close to a clean test: the same
kind of strangers see every version, and a losing version does not cost a
post on the grid.

What is true about the feature at the time of writing, and worth checking
because it moves:

- It needs a **professional account** (creator or business).
- It is a toggle when posting a Reel. Turn it on for every cut.
- After about 24 hours Insights shows enough to read. Small accounts may need
  48.
- Sharing to followers is manual, or automatic after a strong first few days
  if the user turned that on.

If any of that differs from what the user sees in the app, the app is right.

## Step 1: set up the test so it can be read

Before posting, confirm these, because each one broken is a second variable:

1. **All five posted inside the same hour.** Morning and evening audiences
   differ more than hooks do.
2. **Same caption, same audio, same cover, same hashtags.** Only the cut
   differs. Write the caption once with `/ig-caption` and paste it five times.
3. **Do not share any of them to followers until the read.** That breaks the
   comparison.
4. **Write down which file is which.** V1 to V5, and the first spoken line of
   each, in a file the user keeps. This becomes `results.tsv`.

Nothing here posts. The user posts all five.

## Step 2: read it at 24 hours

Ask the user for, per cut, whatever Insights shows: **views, skip rate,
average watch time, shares, saves, follows**. Screenshots are fine; transcribe
them into a TSV:

```
variant	hook	views	skip_rate	avg_watch	length	shares	saves	follows
V1	Proposals used to take me five hours.	812	41	9.8	17.5	14	22	3
V2	I billed four hours a week for formatting.	774	52	7.1	17.9	6	9	1
...
```

Skip rate is the percentage who swiped away in the first three seconds. It is
the hook's own grade, so it is the primary metric when it is there. Without it
the script falls back to average watch %, then sends, and says the test is
weaker for it.

```bash
python3 trial.py results.tsv
```

## Step 3: say what it means, honestly

The script calls one of four verdicts. Report it as it is:

| verdict | meaning | what to do |
| --- | --- | --- |
| **CLEAR** | first beat second by more than noise (z ≥ 1.96) | share the winner to followers, log it as a win |
| **LEAN** | probably better, not proven (z 1.0 to 1.96) | fine to share it, log it as a lean |
| **TIE** | the hooks did not separate | the open was not the variable. Share any; next test changes something else |
| **TOO EARLY** | a cut has under 300 views | wait, read it again |

Do not let the user talk a TIE into a win because one number is bigger. A
14-view gap at 800 views is a coin landing heads. Saying so is the entire
value of this step.

If the script prints **CONFLICT**, one cut held the open best and a different
one earned clearly more sends. Explain the trade: the first wins today's reach,
the second wins reach that compounds through shares. The user picks.

Read the losers too. If the cold open (V4) beat its own hook without one,
that is a finding about this account's audience that will hold across topics.
If the tight cut (V5) won, cut tighter by default from now on.

## Step 4: close the loop

On the user's "yes", log it:

```bash
python3 trial.py results.tsv --log --test-id {short-name}
```

That appends every cut, its result and its formula to
`~/.claude/instagram/hooks-ledger.tsv`. `/ig-reel` reads it before writing the
next three hooks, and `/ig-strategy` reads it so a topic you have tested does
not come back as new.

`python3 trial.py --history` shows the running record by formula. A formula
that wins three tests is proven for this account; one that loses twice and
never wins should stop being offered. One test proves nothing; the ledger is
what turns twenty noisy tests into a real answer.

## Output

```
TRIAL  ·  5 variants  ·  3,905 views  ·  ranked by hold at 3s
  -> V1   812  59.0%  56.0%  17.2/1k sends   "Proposals used to take me..."
     V4   688  56.0%  50.2%  13.1/1k sends   "[Last month that closed...]"
     ...
  VERDICT  LEAN   V1 vs V4 on hold at 3s  (z = 1.17)

V1 is probably better, not proven. The time-collapse open held 3 points more
than the cold open, which at these view counts could be luck. Both beat the
"steal this" open by 14 points, and that gap is real.

Share V1 to followers. Log it as a lean? "yes" to log.
```
