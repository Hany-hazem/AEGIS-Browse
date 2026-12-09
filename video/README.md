# AEGIS-Browse demo video

The hackathon demo video: **the system working, not just the idea.** Every number,
verdict, and screen on camera is real output from this repo's own stack — the local
API + worker + GPU models — captured by the scripts in this folder.

Final video: `out/aegis-demo.mp4` (1920x1080, 30 fps, ~2:25, English narration by
Hany's cloned voice — the same narrator as the ELsayes videos — plus a synthesized
music bed).

## Pipeline (same recipe as the ELsayes presentation videos)

1. **Run the real system** — API (`:8200`), worker, dashboard (`:5173`), models via
   `agent/scripts/run_models.sh`. Evidence captured into `captures/`:
   - `captures/fake_browser.txt` — 23/23 fixture pages classified by the live stack
   - `captures/demo_run.txt` — the 7-scenario demo suite, 7/7 passed, incl. the real
     ar-EG daily digest
   - `captures/health_local.json` / `health_cloud.json` — live `/v1/health`
2. **Record footage** — `node record.mjs` (Playwright, 1600x900 webm) drives the real
   dashboard: demo-mode hero shots + live-mode shots with a parent JWT (real data from
   the demo run). `--only=<name>` re-records single shots; `--smoke` renders one frame
   per shot for QA. Raw recordings: `captures/footage/` (gitignored), converted 1080p
   clips: `captures/clips/`, trimmed segments used by the video: `public/clips/`.
3. **Narration** — `python3 scripts/narrate.py` synthesizes each line of
   `narration.json` with VoiceStudio (`127.0.0.1:3900`, cloned profile "Hany N") and
   measures durations into `public/voice/durations.json`.
4. **Music** — `python3 scripts/music.py` synthesizes the bed with numpy (no stock
   music, no API keys): `public/music.wav` (gitignored, deterministic).
5. **Timings** — `node scripts/build_timings.mjs` turns measured narration durations
   into `src/timings.ts` (scene boundaries + music-ducking windows).
6. **Render** — `npm run render` (Remotion 4, h264 crf 18, yuv420p — same config as
   ELsayes). QA with `npx remotion still AegisDemo out/test/f<N>.png --frame=<N>`.

## Structure

- `src/` — the composition: `Main.tsx` (audio layout + scene sequencing),
  `scenes/` (10 scenes), `components/ui.tsx` (shared kit), `realdata.ts`
  (every on-screen number, verbatim from `captures/`), `theme.ts` (brand palette +
  bundled IBM Plex fonts, latin + arabic for the RTL moment).
- `record.mjs` — the Playwright footage recorder.
- `narration.json` — the script (10 segments).
- `scripts/` — narrate / music / timings builders.
- `public/` — fonts, logo, voice wavs, trimmed clips, music.

## Story (what the video proves)

1. intro — what AEGIS is
2. trade-off — block-everything vs watch-everything; the third way
3. how — Sentinel rules -> two judges -> System 2 LLM, all on the family's own AI PC
4. real verdicts — the Arabic scam, the prompt injection, the values-layer block, and
   the school health lesson that context *allows* (all four from the 23/23 run)
5. break-glass — the real escalation flow: fired=True, vault 200, evidence 200,
   ledger ['alert', 'breakglass_release']
6. care — self-harm content gets helplines 16328/16000, never a scary block screen
7. proof — the demo suite terminal, 7/7 passed, typed from the real capture
8. dashboard tour — real footage: calm digest (EN + full RTL AR), stats, shared
   ledger, break-glass alerts with sealed evidence
9. privacy — what never leaves the device; what the server keeps instead
10. outro — links + team

## Regenerating from scratch

```sh
npm install
python3 scripts/music.py            # -> public/music.wav
python3 scripts/narrate.py          # needs VoiceStudio container + profile 794d3115
node scripts/build_timings.mjs      # -> src/timings.ts
npm run render                      # -> out/aegis-demo.mp4
```

Footage re-recording needs the live stack (API + worker + dashboard + models) and the
parent JWT in `/tmp` — see `record.mjs` header.
