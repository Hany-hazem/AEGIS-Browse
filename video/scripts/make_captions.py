"""Build narration-synced subtitle cues for the demo video.

faster-whisper (small.en, word timestamps) aligns the ACTUAL voice track to the
EXACT narration.json text, so every burned-in caption appears when it is spoken.
Outputs:
  - src/captions.ts        (typed cue list, imported by components/Captions.tsx)
  - public/aegis-demo.srt  (sidecar for editors / players with soft-sub support)

Run from video/ after scripts/narrate.py (needs public/voice/*.wav + durations.json
and src/timings.ts for the global scene offsets):
    python3 scripts/make_captions.py [--model small.en]
"""
import difflib
import json
import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
FPS = 30
HOLD_GAP = 1.2  # hold a cue across small inter-sentence gaps, cap longer ones
# cue length is capped by split_long(limit=72): a <=72-char cue renders as one
# line, and a one-line bar horizontally clears every scene's bottom corner labels.

model_name = "small.en"
if "--model" in sys.argv:
    model_name = sys.argv[sys.argv.index("--model") + 1]

segs = json.loads((root / "narration.json").read_text())
durs = json.loads((root / "public/voice/durations.json").read_text())

# scene offsets: voice id -> voiceFrom (absolute frame where the wav starts)
t_src = (root / "src" / "timings.ts").read_text()
_m = re.search(r"SCENES: SceneTiming\[\] = (\[[\s\S]*?\]);", t_src)
assert _m, "SCENES block not found in src/timings.ts"
block = re.sub(r",\s*([\]}])", r"\1", _m.group(1))  # tolerate trailing commas
scene_by_voice = {s["voice"]: s for s in json.loads(block)}


def norm(tok: str) -> str:
    return re.sub(r"[^a-z0-9']", "", tok.lower())


def tokens_with_pos(text: str):
    """[(token, start_idx)] for word-ish tokens, keeping positions for slicing."""
    return [(m.group(0), m.start()) for m in re.finditer(r"[\w'’]+(?:[.\-][\w'’]+)*", text)]


def sentences_of(text: str):
    """Sentence spans (start, end) in the original text, split after . ? !"""
    spans = []
    for m in re.finditer(r"[^.?!]+[.?!]*", text):
        s = m.group(0)
        lead = len(s) - len(s.lstrip())
        if s.strip():
            spans.append((m.start() + lead, m.end()))
    # merge fragments that are just trailing punctuation of the previous sentence
    return spans


def split_long(text: str, limit: int = 72):
    """Split an over-long sentence at the comma/semicolon closest to its middle,
    recursively, until every piece fits `limit` chars. Short sentences stay whole.
    The limit matters: a <=72-char cue renders as ONE line, and a one-line caption
    bar (x~394-1526) horizontally clears every scene's bottom corner labels.
    Clause fragments like 'and escalates.' read badly, hence comma/semicolon only."""
    if len(text) <= limit:
        return [text]
    best, best_d = None, 1e9
    mid = len(text) // 2
    for m in re.finditer(r",|;", text):  # clause boundaries only - never conjunctions
        d = abs(m.start() - mid)
        if d < best_d:
            best, best_d = m, d
    if best is None or best_d > len(text) // 3:
        return [text]
    cut = best.start() + (1 if best.group(0) == "," else 0)
    a, b = text[:cut].strip(), text[cut:].strip()
    if len(a) < 25 or len(b) < 25:
        return [text]
    return split_long(a, limit) + split_long(b, limit)


def srt_time(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def main() -> None:
    from faster_whisper import WhisperModel

    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    prompt = " ".join(s["text"] for s in segs)[:220]

    cues = []  # (start_abs, end_abs, text)
    report = []
    for seg in segs:
        sid, text = seg["id"], seg["text"]
        voice_from = scene_by_voice[sid]["voiceFrom"] / FPS  # absolute seconds
        wav = root / "public" / "voice" / f"{sid}.wav"

        wsegs, _ = model.transcribe(
            str(wav), language="en", word_timestamps=True, beam_size=5,
            temperature=0.0, condition_on_previous_text=False,
            initial_prompt=prompt, vad_filter=False,
        )
        wwords = []  # (normalized, start, end)
        for ws in wsegs:
            for w in (ws.words or []):
                n = norm(w.word)
                if n:
                    wwords.append((n, float(w.start), float(w.end)))

        # --- align known tokens to whisper tokens (order-preserving difflib) ---
        known = tokens_with_pos(text)
        knorm = [norm(t) for t, _ in known]
        match = {}  # known idx -> (start, end)
        sm = difflib.SequenceMatcher(a=knorm, b=[w[0] for w in wwords], autojunk=False)
        for _tag, a1, a2, b1, b2 in sm.get_opcodes():
            if a2 - a1 == b2 - b1:
                for i in range(a2 - a1):
                    match[a1 + i] = (wwords[b1 + i][1], wwords[b1 + i][2])
        cov = len(match) / max(1, len(knorm))

        # interpolate unmatched tokens between matched neighbours
        times = [None] * len(knorm)
        for i, v in match.items():
            times[i] = v
        idxs = sorted(match)
        for i in range(len(knorm)):
            if times[i] is not None:
                continue
            prev = max((j for j in idxs if j < i), default=None)
            nxt = min((j for j in idxs if j > i), default=None)
            if prev is not None and nxt is not None:
                frac = (i - prev) / (nxt - prev)
                st = times[prev][1] + frac * (times[nxt][0] - times[prev][1])
                times[i] = (st, st + 0.05)
            elif prev is not None:
                st = times[prev][1] + 0.05 * (i - prev)
                times[i] = (st, st + 0.05)
            elif nxt is not None:
                st = max(0.0, times[nxt][0] - 0.05 * (nxt - i))
                times[i] = (st, st + 0.05)
            else:
                vd = durs[sid]
                times[i] = (i / len(knorm) * vd, (i + 1) / len(knorm) * vd)

        # --- build cues sentence by sentence, on the known text ---
        seg_cues = []
        sent_spans = sentences_of(text)
        # map token idx -> sentence idx
        tok_sent = {}
        for si, (s0, s1) in enumerate(sent_spans):
            for ti, (tok, pos) in enumerate(known):
                if s0 <= pos < s1:
                    tok_sent[ti] = si
        # per-sentence cues; over-long sentences split, pieces re-timed by char count
        seg_cues = []
        for si, (s0, s1) in enumerate(sent_spans):
            tidx = [ti for ti in range(len(known)) if tok_sent.get(ti) == si]
            if not tidx:
                continue
            sent_text = text[s0:s1].strip()
            st = times[tidx[0]][0]
            en = times[tidx[-1]][1]
            pieces = split_long(sent_text)
            total = sum(len(p) for p in pieces)
            t = st
            for p in pieces:
                span = (en - st) * len(p) / total
                seg_cues.append([t, t + span, p])
                t += span
        # hold each cue until the next starts (cap long silent gaps), drop tiny
        for i, c in enumerate(seg_cues):
            nxt = seg_cues[i + 1][0] if i + 1 < len(seg_cues) else None
            end = c[1]
            if nxt is not None and nxt - end < HOLD_GAP:
                end = nxt - 0.02
            elif nxt is not None:
                end = min(end + 0.35, end + (nxt - end) * 0.3)
            c[1] = max(c[0] + 0.4, end)
        seg_cues = [c for c in seg_cues if c[1] - c[0] >= 0.35]

        for st, en, tx in seg_cues:
            cues.append((voice_from + st, voice_from + en, tx))
        report.append((sid, cov, len(wwords), len(knorm), len(seg_cues)))
        print(f"{sid}: align {cov:.0%} ({len(match)}/{len(knorm)} tok) "
              f"whisper_words={len(wwords)} cues={len(seg_cues)}", flush=True)

    # --- global sanity: sorted, non-overlapping ---
    cues.sort(key=lambda c: c[0])
    for i in range(1, len(cues)):
        assert cues[i][0] >= cues[i - 1][0] - 1e-6, f"cue overlap at {i}"
        cues[i] = (cues[i][0], max(cues[i][1], cues[i][0] + 0.3), cues[i][2])
    for i in range(1, len(cues)):
        cues[i - 1] = (cues[i - 1][0], min(cues[i - 1][1], cues[i][0] - 0.001), cues[i - 1][2])

    # --- write src/captions.ts ---
    lines = [
        "// GENERATED by scripts/make_captions.py - whisper-aligned narration cues.",
        "// Do not edit by hand. Times are absolute video seconds.",
        "export type Cue = { start: number; end: number; text: string };",
        "export const CAPTIONS: Cue[] = [",
    ]
    for st, en, tx in cues:
        lines.append(f"  {{ start: {st:.3f}, end: {en:.3f}, text: {json.dumps(tx)} }},")
    lines.append("];")
    (root / "src" / "captions.ts").write_text("\n".join(lines) + "\n")

    # --- write public/aegis-demo.srt ---
    srt = []
    for i, (st, en, tx) in enumerate(cues, 1):
        srt += [str(i), f"{srt_time(st)} --> {srt_time(en)}", tx, ""]
    (root / "public" / "aegis-demo.srt").write_text("\n".join(srt))

    worst = min(r[1] for r in report)
    print(f"\nwrote src/captions.ts ({len(cues)} cues) + public/aegis-demo.srt")
    print(f"span: {cues[0][0]:.1f}s -> {cues[-1][1]:.1f}s | worst alignment: {worst:.0%}")
    if worst < 0.8:
        print("WARNING: alignment below 80% on some segment - review cue timing")


if __name__ == "__main__":
    main()
