---
name: ig-edit
description: >-
  Turn one recording into five Reel cuts that each change one thing - three
  hooks, a cold open, a tight cut - with retimed captions and the ffmpeg
  commands to render them. Use when the user has recorded a reel with several
  hook takes and says "cut this", "make the edits", "make five versions",
  "split the hooks", "I need variants for trial reels", or has a raw take and
  a transcript.
---

# ig-edit

One recording, five edits, built so that a test can tell them apart.

One tool lives in this folder and it runs:

```bash
python3 variants.py take.srt --hooks hooks.txt --video take.mp4 --out cuts/ --render
```

## Why five, and why these five

The point of five cuts is not to have five chances. It is to learn which
opening works for this account, so the next script starts from evidence.
That only happens if **each cut differs from a control in exactly one way**:

| cut | what it is | differs from |
| --- | --- | --- |
| V1 | hook 1 + body | the control |
| V2 | hook 2 + body | V1, hook only |
| V3 | hook 3 + body | V1, hook only |
| V4 | a 1-3.5s payoff line from the body, then the best hook, then the body | the best hook's cut, cold open only |
| V5 | the best hook + body with every pause over 0.3s cut | the best hook's cut, pacing only |

"Best hook" is whichever scores highest on `hookscore.py`. If V2 and V5 win,
you learned the hook *and* that tighter is better. If five cuts each differ in
three ways, one wins and you learned nothing.

## Step 1: how to record it

Tell the user this before they shoot, because it decides whether the tool can
cut anything:

1. **All three hooks back to back, then the body once**, in one take. Same
   framing, same light, same shirt. The hooks are the only thing that is
   supposed to change.
2. **Retakes are fine.** Say the line again. The tool uses the last take of
   each hook, because the last take is the one you stopped on.
3. **Pause a beat between hooks.** Half a second of silence makes the cut clean.
4. Say the hooks as written in `/ig-reel`'s output, or close. The match is
   fuzzy, not exact, but a different sentence will not be found.

## Step 2: get a transcript with timestamps

Any `.srt` or `.vtt` of the whole take: CapCut's auto captions exported, Premiere,
Descript, Whisper locally, or Instagram's own editor. Word-level is not needed,
sentence-level cues are enough.

Put the three hook lines in `hooks.txt`, one per line, in the order `/ig-reel`
ranked them.

## Step 3: run it

```bash
python3 variants.py take.srt --hooks hooks.txt --video take.mp4 --out cuts/
```

It prints where it found each hook, how many takes there were, and the five
cuts with their lengths. It writes `cuts/v1.srt` .. `v5.srt` (captions retimed
to each cut) and `cuts/cut.sh` (one ffmpeg command per cut). Add `--render` to
run ffmpeg now; without it the user can run `cut.sh` themselves.

If a hook is not found, the wording drifted. Show the user the nearest cue and
ask, or pass `--match 0.5`. Never guess at a timestamp.

## Step 4: check, then finish in their editor

Watch the first three seconds of each cut, or ask the user to. Things the tool
cannot see and you should ask about:

- **A jump cut that lands mid-gesture.** Nudge the cut in their editor.
- **The cold open line does not stand alone** without the setup. Pick another
  line and re-cut V4 by hand from the printed timestamps.
- **On-screen text.** The hook card from `/ig-reel` goes on at frame 1 in each
  cut, and it must change with the hook. A V2 with V1's text card is a second
  variable.

Everything else - music, colour, burned captions, b-roll - must be **identical
across all five**. If the user adds b-roll to one, it goes on all of them.

## Step 5: hand off

```
FIVE CUTS READY
  V1  17.5s  control              "Proposals used to take me five hours."
  V2  17.9s  hook (2 vs 1)        "I billed four hours a week for formatting."
  V3  17.3s  hook (3 vs 1)        "Steal the proposal template that did it."
  V4  20.3s  cold open (vs V2)    [Last month that closed $18,000...]
  V5  15.6s  pacing (vs V2)       same words as V2, 2.3s of pauses cut

Next: /ig-trial to post them as Trial Reels and read the result in 24h.
```

Nothing is uploaded or posted by this skill. Files stay on the user's machine.
