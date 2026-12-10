# AEGIS Browser demo video

The demo video: **the system working, not just the idea.** Every number, verdict,
and screen on camera is real output from this repo's own stack — the local API +
worker + GPU models — captured by the scripts in this folder.

Final video: `out/aegis-demo.mp4` (1920x1080, 30 fps, **~5:00**, English narration
by Hany's cloned voice — the same narrator as the ELsayes videos — plus a
synthesized music bed and burned-in subtitles, `public/aegis-demo.srt` for soft-sub
players).

## Pipeline (same recipe as the ELsayes presentation videos)

1. **Run the real system** — API (`:8200`), worker, dashboard (`:5173`), models via
   `agent/scripts/run_models.sh`. Evidence captured into `captures/`:
   - `captures/fake_browser.txt` — 24/24 fixture pages classified by the live stack
     (verdict cache cleared first, so every number is cold-pipeline latency:
     mean 835 ms, 0% cache hits). Includes the Egyptian-values fixture
     (`edu_eldar_eg`, Eldar curriculum lesson) next to the alcohol-education pair
     that proves the values layer distinguishes promotion from education.
   - `captures/demo_run.txt` — the 7-scenario demo suite, 7/7 passed, incl. the real
     ar-EG daily digest
   - `captures/live_probes.json` — live break-glass probe: fired=True, release 200,
     evidence 200 (sealed Arabic scam text), real alert id, settings JSON, ledger
   - `captures/failclosed_run.txt` — fail-closed proof: worker up → down → up,
     with the exact `block / checker_unavailable` verdict while the worker is stopped
   - `captures/health_local.json` / `health_cloud.json` — live `/v1/health`
   - Producers: `python3 scripts/probe_live.py` and `scripts/fc_probe.py`
     (run from `agent/` with the stack up; secrets read from `agent/.env`, never printed)
2. **Record footage** — `node record.mjs` (Playwright, 1600x900 webm) drives the real
   dashboard: demo-mode hero shots + live-mode shots with a parent JWT (real data from
   the demo run). `node record_ext.mjs` records the extension's teen-facing screens
   standalone (URL params only, served from `extension/` on `:8090`, card auto-zoomed
   to fill frame) + the live settings screen. `--only=<name>` re-records single shots;
   `--smoke` renders one frame per shot for QA. Raw recordings: `captures/footage/`
   (gitignored), converted 1080p clips: `public/clips/`.
3. **Narration** — `python3 scripts/narrate.py` synthesizes each line of
   `narration.json` with VoiceStudio (`127.0.0.1:3900`, cloned profile "Hany N") and
   measures durations into `public/voice/durations.json`. TTS conventions: no
   em-dashes, "A I" spelled out.
4. **Music** — `python3 scripts/music.py --seconds 320` synthesizes the bed with
   numpy (no stock music, no API keys): `public/music.wav` (gitignored, deterministic).
5. **Timings** — `node scripts/build_timings.mjs` turns measured narration durations
   into `src/timings.ts` (scene boundaries + music-ducking windows). The PLAN's
   `extra` values are budgeted so the cut lands at ~5:00.
6. **Subtitles** — `python3 scripts/make_captions.py` aligns the voice track to the
   exact `narration.json` text with faster-whisper (`small.en`, word timestamps) and
   writes `src/captions.ts` (burned-in caption overlay, timed to the spoken word)
   plus `public/aegis-demo.srt` (sidecar). Re-run after any narration change.
7. **Render** — `npm run render` (Remotion 4, h264 crf 18, yuv420p — same config as
   ELsayes). QA with `npx remotion still AegisDemo out/test/f<N>.png --frame=<N>`.

## Structure

- `src/` — the composition: `Main.tsx` (audio layout + scene sequencing, fully
  data-driven from `timings.ts`), `scenes/` (17 scenes), `components/ui.tsx`
  (shared kit), `realdata.ts` (every on-screen number, verbatim from `captures/`),
  `theme.ts` (brand palette + bundled IBM Plex fonts, latin + arabic for the RTL moments).
- `record.mjs` / `record_ext.mjs` — the Playwright footage recorders.
- `narration.json` — the script (17 segments, in video order).
- `scripts/` — narrate / music / timings builders + the live evidence probes.
- `public/` — fonts, logo, voice wavs, trimmed clips, music.

## Story (what the video proves)

1. intro — what AEGIS is
2. trade-off — block-everything vs watch-everything; the third way
3. how — Sentinel rules -> two judges -> System 2 LLM, all on our own AI servers
4. architecture — the whole system: extension -> local API -> 4 models on our own
   servers, verdict cache, circuit breaker, live `/v1/health` panel
5. real verdicts — the Arabic scam, the prompt injection, the values-layer block,
   and the Egyptian curriculum lesson that context *allows* (from the 24/24 run)
6. more verdicts — cyberbullying, self-harm care, gambling/dating/immodest blocks,
   piracy, and the injection-vs-education contrast (8 more real rows)
7. break-glass — the real escalation flow: fired=True, vault 200, evidence 200
8. the vault — how sealed evidence works: encrypted at rest, keyed to one alert,
   released only by parent consent, visible to the teen in the ledger
9. care — self-harm content gets helplines 16328/16000, never a scary block screen
10. the teen's screens — recorded extension UI: calm scam care screen, Egyptian
    Knowledge Bank instead of a dead end, help screen, honest "can't check" screen,
    rate-limit pause
11. resilience — fail-closed, proven live: worker stopped -> pages block with an
    honest screen, study sites keep working, worker back -> checking resumes
12. proof — the demo suite terminal, 7/7 passed, typed from the real capture
13. dashboard tour — real footage: calm digest, stats, shared ledger, break-glass
    alerts with sealed evidence, full RTL Egyptian Arabic finale
14. parent controls — the settings screen (live, Arabic) + the real policy config:
    age bands with written rules, values strictness, live settings JSON
15. privacy — what never leaves the device; what the server keeps instead
16. recap — the numbers again: 24/24, 835 ms, 7/7, 4 models, 0 third-party trackers
17. outro — links + team

## Regenerating from scratch

```sh
npm install
python3 scripts/music.py --seconds 320   # -> public/music.wav
python3 scripts/narrate.py               # needs VoiceStudio container + profile 794d3115
node scripts/build_timings.mjs           # -> src/timings.ts
python3 scripts/make_captions.py         # needs faster-whisper; -> src/captions.ts + .srt
npm run render                           # -> out/aegis-demo.mp4
```

Footage re-recording needs the live stack (API + worker + dashboard + models) and the
parent JWT in `/home/hani/.hermes/cache/scratch/aegis_parent.jwt` — see `record.mjs`
header. The extension screens only need `python3 -m http.server 8090` from `extension/`.
