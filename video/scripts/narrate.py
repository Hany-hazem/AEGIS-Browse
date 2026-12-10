"""Generate public/voice/<id>.wav for every segment in narration.json with the local VoiceStudio
voice profile (same settings as the ELsayes explainer), and write public/voice/durations.json.
The API key is read from the running voicestudio container env -- never printed, never stored here.

usage (from video/):  python3 scripts/narrate.py [segment_ids,comma_separated] [--force]
"""
import json
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

root = Path(__file__).resolve().parent.parent
out_dir = root / "public" / "voice"
out_dir.mkdir(parents=True, exist_ok=True)

args = [a for a in sys.argv[1:] if a != "--force"]
force = "--force" in args
only = set(args[0].split(",")) if args else None
PROFILE = "794d3115"  # "Hany N" voice profile in the local VoiceStudio container
SETTINGS = {"language": "English", "seed": "7", "num_step": "64", "guidance_scale": "3.0"}
TRIM = ("silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
        "silenceremove=start_periods=1:start_threshold=-45dB,areverse,loudnorm=I=-18:TP=-1.5:LRA=11,aresample=24000")


def api_key() -> str:
    out = subprocess.check_output(
        ["docker", "inspect", "voicestudio", "--format", "{{range .Config.Env}}{{println .}}{{end}}"],
        text=True)
    for line in out.splitlines():
        if line.startswith("OMNIVOICE_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("voicestudio container has no OMNIVOICE_API_KEY -- is it running? (docker start voicestudio)")


def generate(text: str, out: Path, key: str) -> None:
    b = uuid.uuid4().hex
    fields = {"text": text, "profile_id": PROFILE, **SETTINGS}
    body = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                    for k, v in fields.items())
    body += f"--{b}--\r\n".encode()
    req = urllib.request.Request("http://127.0.0.1:3900/generate", data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}",
                                          "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        data = r.read()
    if not data.startswith(b"RIFF"):
        raise SystemExit(f"{text[:40]!r}: {data[:300]!r}")
    out.write_bytes(data)


def seconds(f: Path) -> float:
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)]))


segs = json.loads((root / "narration.json").read_text())
key = api_key()
for seg in segs:
    sid, text = seg["id"], seg["text"]
    out = out_dir / f"{sid}.wav"
    if only:
        # Partial mode: re-synthesize exactly the listed ids (even though their wavs exist).
        if sid not in only:
            continue
    elif out.exists() and not force:
        continue
    raw = out_dir / f"{sid}.raw.wav"
    t0 = time.time()
    generate(text, raw, key)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-af", TRIM, str(out)], check=True)
    raw.unlink()
    print(sid, round(seconds(out), 2), f"({time.time()-t0:.0f}s gen)", flush=True)

durations = {sid: round(seconds(out_dir / f"{sid}.wav"), 3) for sid, _ in
             ((s["id"], s["text"]) for s in segs) if (out_dir / f"{sid}.wav").exists()}
(out_dir / "durations.json").write_text(json.dumps(durations, indent=1))
print("total", round(sum(durations.values()), 1))
