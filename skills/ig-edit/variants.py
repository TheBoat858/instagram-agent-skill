#!/usr/bin/env python3
"""
variants.py - turn one recording into five Reels that differ only where a test
can learn something: the first three seconds.

The workflow: you record all three hooks from /ig-reel back to back, then the
body once. Retakes are fine. Export a transcript with timestamps (.srt or .vtt
from CapCut, Premiere, Descript, Whisper, anything), give this the three hook
lines, and it finds each hook in the take, finds the body, and writes five
cuts:

    V1  hook 1 + body                 control
    V2  hook 2 + body                 differs from V1 only in the hook
    V3  hook 3 + body                 differs from V1 only in the hook
    V4  cold open + best hook + body  a 2-3s payoff line from the body first
    V5  best hook + body, tightened   same words as the best, every pause cut

Each one changes exactly one thing against a control, which is what makes the
Trial Reels result readable afterwards. Five edits that differ in everything
teach you nothing when one wins.

When a hook was said more than once, the last take is used, because the last
take is the one you stopped on.

Usage
  python3 variants.py take.srt --hooks hooks.txt
  python3 variants.py take.srt --hooks hooks.txt --video take.mp4 --out cuts/
  python3 variants.py take.srt --hooks hooks.txt --video take.mp4 --out cuts/ --render
  python3 variants.py take.srt --hooks hooks.txt --json

Writes, into --out: one .srt per variant with retimed captions, and cut.sh,
which runs ffmpeg to produce v1.mp4 .. v5.mp4. --render runs it for you.
Nothing is uploaded anywhere. The files stay on your machine.
"""

import argparse
import difflib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    sys.path.insert(0, os.path.join(HERE, "..", "ig-reel"))
    from hookscore import run as score_hook       # noqa: E402
except Exception:
    score_hook = None

TIME_RE = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})")
WORD_RE = re.compile(r"[a-z0-9$%']+")
PAD = 0.08            # seconds kept either side of a cut so words are not clipped


# ---------------------------------------------------------------- transcript

def to_sec(m):
    h, mi, s, ms = m.groups()
    return int(h or 0) * 3600 + int(mi) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def parse_cues(path):
    text = open(path, encoding="utf-8-sig").read().replace("\r", "")
    cues = []
    for block in re.split(r"\n\s*\n", text):
        lines = [l for l in block.strip().split("\n") if l.strip()]
        for i, line in enumerate(lines):
            if "-->" in line:
                ms = list(TIME_RE.finditer(line))
                if len(ms) < 2:
                    break
                body = " ".join(lines[i + 1:])
                body = re.sub(r"<[^>]+>", "", body).strip()
                if body:
                    cues.append({"start": to_sec(ms[0]), "end": to_sec(ms[1]), "text": body})
                break
    cues.sort(key=lambda c: c["start"])
    if not cues:
        sys.exit(f"variants.py: no timed cues found in {path}. Export .srt or .vtt.")
    return cues


def norm(text):
    return WORD_RE.findall(text.lower().replace("’", "'"))


def find_takes(hook, cues, threshold):
    """Every window of consecutive cues that reads as this hook, best first per region."""
    target = norm(hook)
    if not target:
        return []
    found = []
    for i in range(len(cues)):
        words = []
        for j in range(i, min(i + 6, len(cues))):
            words += norm(cues[j]["text"])
            ratio = difflib.SequenceMatcher(None, target, words).ratio()
            if ratio >= threshold:
                found.append({"i": i, "j": j, "ratio": ratio,
                              "start": cues[i]["start"], "end": cues[j]["end"]})
            if len(words) > len(target) * 1.6:
                break
    # collapse overlapping windows to the best one each
    found.sort(key=lambda t: (-t["ratio"], t["j"] - t["i"]))
    kept = []
    for t in found:
        if all(t["j"] < k["i"] or t["i"] > k["j"] for k in kept):
            kept.append(t)
    return sorted(kept, key=lambda t: t["start"])


def locate(cues, hooks, threshold):
    takes, used, firsts, lasts = [], set(), [], []
    for n, h in enumerate(hooks):
        all_takes = find_takes(h, cues, threshold)
        if not all_takes:
            sys.exit(f"variants.py: could not find hook {n + 1} in the transcript:\n"
                     f"  \"{h}\"\nCheck the wording, or lower --match (now {threshold}).")
        takes.append({"hook": h, "n": n + 1, "takes": len(all_takes), **all_takes[-1]})
        for t in all_takes:
            used.update(range(t["i"], t["j"] + 1))
        firsts.append(all_takes[0]["i"])
        lasts.append(all_takes[-1]["j"])
    after = list(range(max(lasts) + 1, len(cues)))
    before = list(range(0, min(firsts)))
    body_idx = [k for k in (after if len(after) >= len(before) else before) if k not in used]
    if not body_idx:
        sys.exit("variants.py: found the hooks but no body. Record the body after "
                 "(or before) all three hooks in the same take.")
    return takes, body_idx


# ---------------------------------------------------------------- cutting

def spans_for(idx_list, cues, tighten, gap):
    """Cue indexes to time spans to keep. Untightened keeps the natural pauses
    between neighbouring cues; tightened drops any pause longer than `gap`."""
    spans, prev = [], None
    for k in idx_list:
        s, e = max(0.0, cues[k]["start"] - PAD), cues[k]["end"] + PAD
        joins = spans and prev == k - 1 and (not tighten or s - spans[-1][1] <= gap)
        if joins:
            spans[-1][1] = max(spans[-1][1], e)
        else:
            spans.append([s, e])
        prev = k
    return spans


def pick_cold_open(cues, body_idx):
    """A short, concrete line from the back half of the body: the payoff, played first."""
    back = body_idx[len(body_idx) // 2:]
    best, best_score = None, -1
    for k in back:
        c = cues[k]
        dur = c["end"] - c["start"]
        if not 0.8 <= dur <= 3.5:
            continue
        s = score_hook(c["text"])[1] if score_hook else len(re.findall(r"\d", c["text"])) * 10
        if s > best_score:
            best, best_score = k, s
    return best


def build(cues, takes, body_idx, gap):
    if score_hook:
        for t in takes:
            t["score"] = round(score_hook(t["hook"])[1], 1)
    else:
        for t in takes:
            t["score"] = None
    best = max(takes, key=lambda t: t["score"] or 0)
    body = spans_for(body_idx, cues, tighten=False, gap=gap)
    tight_body = spans_for(body_idx, cues, tighten=True, gap=gap)
    span = lambda t: [max(0.0, t["start"] - PAD), t["end"] + PAD]

    variants = []
    for t in takes:
        variants.append({"name": f"V{t['n']}", "changes": "control" if t["n"] == 1
                         else f"hook ({t['n']} vs 1)", "hook": t["hook"],
                         "spans": [span(t)] + body})
    cold = pick_cold_open(cues, body_idx)
    if cold is not None:
        c = cues[cold]
        variants.append({"name": "V4", "changes": f"cold open (vs V{best['n']})",
                         "hook": f"[{c['text']}] {best['hook']}",
                         "spans": [[c["start"] - PAD, c["end"] + PAD], span(best)] + body})
    else:
        variants.append({"name": "V4", "changes": "skipped: no 1-3.5s line in the back half",
                         "hook": "", "spans": []})
    variants.append({"name": "V5", "changes": f"pacing (vs V{best['n']})", "hook": best["hook"],
                     "spans": [span(best)] + tight_body})
    for v in variants:
        v["spans"] = [[round(s, 3), round(e, 3)] for s, e in v["spans"]]
        v["length"] = round(sum(e - s for s, e in v["spans"]), 1)
    return variants, best


def retime(cues, spans):
    """Captions for the cut: each cue that falls inside a kept span, shifted."""
    out, offset = [], 0.0
    for s, e in spans:
        for c in cues:
            if c["start"] >= s - 0.01 and c["end"] <= e + 0.01:
                out.append((c["start"] - s + offset, c["end"] - s + offset, c["text"]))
        offset += e - s
    return out


def srt_time(t):
    t = max(0.0, t)
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{int(h):02}:{int(m):02}:{int(s):02},{int(round((s % 1) * 1000)) % 1000:03}"


def write_srt(path, items):
    with open(path, "w", encoding="utf-8") as f:
        for n, (s, e, text) in enumerate(items, 1):
            f.write(f"{n}\n{srt_time(s)} --> {srt_time(e)}\n{text}\n\n")


def ffmpeg_cmd(video, spans, out):
    parts, labels = [], []
    for n, (s, e) in enumerate(spans):
        parts.append(f"[0:v]trim=start={s}:end={e},setpts=PTS-STARTPTS[v{n}]")
        parts.append(f"[0:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS[a{n}]")
        labels.append(f"[v{n}][a{n}]")
    graph = ";".join(parts) + ";" + "".join(labels) + f"concat=n={len(spans)}:v=1:a=1[v][a]"
    return ["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-filter_complex", graph,
            "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", out]


# ---------------------------------------------------------------- report

def render(takes, variants, best, out=sys.stdout):
    head = f"FIVE CUTS  ·  best hook: {best['n']}  ·  one variable per cut"
    print("\n" + head, file=out)
    print("=" * 78, file=out)
    print("  HOOKS FOUND", file=out)
    for t in takes:
        sc = f"{t['score']:.0f}" if t["score"] is not None else "-"
        extra = f"  ({t['takes']} takes, using the last)" if t["takes"] > 1 else ""
        print(f"    {t['n']}  {t['start']:6.1f}s-{t['end']:5.1f}s  score {sc:>3}  "
              f"\"{t['hook'][:44]}\"{extra}", file=out)
    print("-" * 78, file=out)
    for v in variants:
        if not v["spans"]:
            print(f"  {v['name']}  {v['changes']}", file=out)
            continue
        print(f"  {v['name']}  {v['length']:5.1f}s  {len(v['spans']):>2} cuts  "
              f"{v['changes']:<22} {v['hook'][:34]}", file=out)
    lens = [v["length"] for v in variants if v["spans"]]
    if lens and max(lens) > 90:
        print("\n  Over 90s. Trial Reels and most of the feed want this shorter. "
              "Cut the body first.", file=out)
    print("\n  Post all five as Trial Reels within the same hour, same caption, same "
          "audio.\n  Anything else that differs between them is a second variable "
          "and spoils the read.\n", file=out)


def main():
    ap = argparse.ArgumentParser(description="One recording, five testable cuts.")
    ap.add_argument("transcript", help=".srt or .vtt of the full recording")
    ap.add_argument("--hooks", required=True, help="file with the three hook lines, one per line")
    ap.add_argument("--video", help="the recording, to write ffmpeg commands for")
    ap.add_argument("--out", default="cuts", help="output folder (default ./cuts)")
    ap.add_argument("--render", action="store_true", help="run ffmpeg now")
    ap.add_argument("--gap", type=float, default=0.30,
                    help="V5 cuts any pause longer than this many seconds (default 0.30)")
    ap.add_argument("--match", type=float, default=0.62,
                    help="how closely the transcript must match a hook line (0-1)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    hooks = [l.strip() for l in open(args.hooks, encoding="utf-8")
             if l.strip() and not l.startswith("#")]
    if len(hooks) < 2:
        sys.exit("variants.py: give at least two hook lines (three is the workflow)")
    cues = parse_cues(args.transcript)
    takes, body_idx = locate(cues, hooks, args.match)
    variants, best = build(cues, takes, body_idx, args.gap)

    if args.json:
        print(json.dumps({"hooks": takes, "variants": variants}, indent=2))
    else:
        render(takes, variants, best)

    os.makedirs(args.out, exist_ok=True)
    cmds = []
    for v in variants:
        if not v["spans"]:
            continue
        name = v["name"].lower()
        write_srt(os.path.join(args.out, f"{name}.srt"), retime(cues, v["spans"]))
        if args.video:
            cmds.append(ffmpeg_cmd(args.video, v["spans"], os.path.join(args.out, f"{name}.mp4")))
    if cmds:
        sh = os.path.join(args.out, "cut.sh")
        with open(sh, "w") as f:
            f.write("#!/bin/sh\nset -e\n")
            for c in cmds:
                f.write(shlex.join(c) + "\n")
        os.chmod(sh, 0o755)
        print(f"Wrote {len(cmds)} ffmpeg commands to {sh}")
        if args.render:
            if not shutil.which("ffmpeg"):
                sys.exit("variants.py: ffmpeg is not installed. Run cut.sh once it is.")
            for c in cmds:
                subprocess.run(c, check=True)
                print("  rendered", c[-1])
    print(f"Captions for each cut are in {args.out}/")


if __name__ == "__main__":
    main()
