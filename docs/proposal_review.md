# Proposal review — every assumption, correction and open question (10 Dec 2026)

Prepared for Hany before submission. Sources searched: **Claude Code** logs for this project (11 sessions, 5–9 Dec, `~/.claude/projects/-home-hani-projects-AEGIS-Browse/`, ~100 MB scanned by keyword; plus 17 general sessions), **Antigravity** (91 conversations in `~/.gemini/antigravity/conversation_summaries.db`; 2 are AEGIS work), **this Hermes session** (video + proposal work, 9–10 Dec), the four task briefs (with their `[DECIDED]`/`[ASSUMPTION]`/`[OPEN]` markers), `decisions.md` (ADR-01…38), `measurements.md`, and the on-camera captures. Keyword scans are not exhaustive reads; ADRs, briefs and measurements were read in full.

## A. Corrections you gave today — applied, and corroborated by the logs

You said: **you did Task 1 and Task 4, your teammates did Tasks 2 and 3, and there was no academic teammate.** `proposal.md` now says exactly that (§12, header, §11). The Claude Code logs agree:

- 5 Dec 17:36 (session `16c99ea2`): *"Now we need to divide the tasks… **I took task one**, but we need to make a system design, diagrams, and documentations for the other steps."*
- 7 Dec 01:00 (session `ef4398f9`): *"**do not do task 3 and 2 because these are for my teammates**."*
- 8 Dec 21:10–21:43 (sessions `28c28037`/`e8ca8d87`/`fc250c70`): *"I have a **merged task 3** in main… I just **merged task 2 PR 18**, and now I think we have done the **full 4 tasks**."*

The briefs and ADR-37 repeatedly reference an "academic teammate" (rules, texts, labelling, tip-wording review) — that role never materialised, so §12 now says **"The team"** wrote the rules and texts. **Open: name the real author(s) if you want (§A.2 below), and whether the tip wording / Egyptian Arabic was ever reviewed by anyone** (ADR-37 was `[ASSUMPTION]` "until the academic teammate reviews" it).

## B. Factual errors I found in my own proposal and fixed against the code/ADRs

1. **§4 camera/mic**: the proposal said "camera/mic/location denied". ADR-34 actually allows camera+mic **on exact school video-call origins** (meet.google.com, zoom.us, classroom.google.com, teams.microsoft.com) while blocking new requests elsewhere. Fixed to say so — judges reading ADR-34 would otherwise catch a contradiction.
2. **§13 "ledger pending-send window" listed as cut**: ADR-17 **implemented** it (`send_at = created_at + window`, 30 min, set to **0 in the demo**). Fixed: it is now described as "switching the pending-send window on (mechanism built, ADR-17; 0 in the demo)", not as cut. Manual unlock stays cut (ADR-15), yearly digests need the 1-year report retention (ADR-30, brief B9).
3. **§7 fallback model**: now the exact ID measured on 8 Dec — `nvidia/nemotron-3.5-super-vl:free` with `data_collection: allow` (ADR-21 update), reasoning off — instead of the loose "Free Nemotron 3.5 Super".

Also verified as **fact, not assumption** (no change needed): browser vault 14 days (`VAULT_DAYS: 14`, `extension/background/config.js:10`); 12,000-char text cap and the read-more round (ADR-11, which allows **one** extra round — the brief's assumption of 2 was never what shipped; the proposal cites no round number); `agent_data_level` name (ADR-20, and the on-screen settings JSON shows `"agent_data_level": "standard"`); fallback default-off except demo (ADR-21); rate limits 20/min · 500/day · 2-concurrent + 1,500/day global (ADR-23); 48 cited tips (ADR-37); Law 151/2020 and "hosted server is a config change" (architecture.md:221,231; brief_task1:133,179,182); helplines 16328/16000 (help texts + ADR-37's 16000 tip); dashboard URL, `/v1/health` (all four models up), `v0.3.3-beta` tags (checked live 10 Dec).

## C. Section 13 ("after the hackathon") — item-by-item audit

You said you're not sure about this section. Every item, its source, and my recommendation:

| # | Item as written | Source | Status |
|---|---|---|---|
| 1 | Hosted model server = config change | brief_task1:133, architecture.md:221 | **Grounded.** Keep. |
| 2 | Law 151/2020: parental consent + cross-border licence | brief_task1:179, architecture.md:231 | **Grounded, but half-built**: ADR-04 already stores `consented_at`+`consent_version` at pairing, and brief_task2 sketches a consent screen. What remains is the data-residency decision + a full compliance pass. Recommend rewording to match. |
| 3 | Review/grow the test set | measurements.md "To measure next": `[ ] Held-out labels reviewed by Hany`; ADR-26 | **Grounded.** It is a real open TODO. Keep. |
| 4 | More devices/surfaces (mobile, macOS) | brief out-of-scope lists | **Grounded** — note Linux builds *did* ship (v0.3.3 has a Linux `.tar.xz`), and §10 already says "mobile/macOS" only. Keep. |
| 5 | Richer perception (video/audio beyond thumbnails) | brief out-of-scope: "full video/audio/screenshot analysis" | **Grounded.** Keep. |
| 6 | Cut-list features | ADR-15 (manual unlock cut), ADR-30 (1-year retention "needed for yearly digests") | **Fixed** (see B.2). Keep the fixed wording. |
| — | **Missing**: brief_task2:88 says *"Out of scope for the hackathon: password reset emails, Google sign-in, two parents per family. **Mention them as 'next steps' in the proposal.**"* | brief_task2 | **Recommend adding** as item 7 — the brief explicitly instructs it. Your call. |

## D. Assumption ledger — what the briefs assumed, and what happened

Resolved and shipped as designed (no proposal impact): judge 2 choice `[OPEN]` → ADR-07 (Nemotron 3.5 CS, different vendor/base); VRAM `[OPEN]` → measured, ADR-29 layout (Qwen4 alone on the 4070 Ti, judges on the 3060); latency `[OPEN]` → measured (ADR-12 deadlines replaced with measured p95+20%); pairing endpoints `[ASSUMPTION]` → ADR-04; counting-rules sharing `[ASSUMPTION]` → shared code, tested both ends; `allow_third_party_fallback` default `[ASSUMPTION: true]` → ADR-21 flipped it to **false by default, true only in the demo `.env`** — the proposal already matches ADR-21, not the stale assumption.

Still assumptions, **not cited** in the proposal (fine, listed for completeness): daily-report interval N=15 min; baseline = 4 rolling weeks; repeat-visit trigger N=2; digest `pending_send` window 30 min (mechanism shipped, demo=0).

Open risks the proposal should keep owning (§10 already says all three): tip wording + Egyptian Arabic never reviewed by a specialist (the academic-teammate role never existed); no judge published on Egyptian-dialect pages; held-out labels are a draft pending your review (14 pages, Wilson CIs in §8).

## E. Who did what, per the logs (map for §12 sanity)

| When | Tool / person | What |
|---|---|---|
| 5–8 Dec | **Claude Code** (11 sessions) | Kickoff + task split ("I took task one"), briefs, Task 1 (agents, guardrails, router, worker, API), Task 4 support ("do not do task 3 and 2"), ADR-01…38, measurements, Render deploy, eval runs; 8 Dec handover `.md` + full-system test after the merges |
| 6–8 Dec | **Teammates** | Task 3 merged to main, Task 2 merged as PR 18 (both 8 Dec, per your messages in the CC logs) |
| 9 Dec | **Antigravity** (2 conversations: "Aegis Rate Limit Queue and Build", "Git Branch Checkout Error Fix") | v0.3.3 load-aware classify queue + soft daily cap, deterministic FIFO-queue test, bundled-extension upgrade across beta builds (commits `f3961d9`, `0739935`, `c749dad`, 9 Dec 20:11–21:04) |
| 9–10 Dec | **Hermes** (this session) | Demo video v1→v5 (`7e45c0c`→`2dbe7a5`), subtitle pipeline, `proposal.md` (`9a5c779`), Word build (`77daeda`) |

If §12 should credit the tools' contribution anywhere (some hackathons ask how AI was used), say so and I'll add a line — the proposal currently doesn't mention the agent tooling.

## F. Assumptions from this session (video + proposal), by status

**You confirmed these (no action):** "AEGIS Browser" spelling · no hackathon/AOU wording in the *video* · 5-minute runtime · Egyptian-values example · "our own ai servers" · no semi-transparent cards, one-by-one reveals (v5) · subtitles burned in.

**My choices you haven't objected to — confirm or correct:** caption bar style/position and the 72-char one-line cue rule · the SDG pills and the closing narration line ("For UN SDG three, four, and sixteen point two" — the SDG mapping itself comes from the repo README, the wording is mine) · using your cloned voice (VoiceStudio profile "Hany N") for narration · committing the rendered MP4 to git · the proposal's 13-section structure · "The team" as author of rules/texts (name names?) · headline "8/8 twice" from the 8 Dec Render runs while §8 discloses the 10 Dec 7/7-with-skip re-run.

**Verified, not assumed:** every number in §8 (each row cites measurements.md or a dated capture) · the team split (your message + the CC logs above) · vault days, fallback model, rate limits, consent records (code/ADRs, section B) · dashboard + health + releases (checked live 10 Dec).

## G. Questions — the short list before you submit

1. §12: which teammate owns Task 2 and which owns Task 3, or keep the joint line?
2. §12: who actually wrote the rules/texts (age rules, values layer, tips, safe links, help texts, test labels)? And was the Egyptian-Arabic tip wording reviewed by anyone?
3. §13: approve items 1–6 as written (2 gets the consent nuance, 6 the fixed wording)?
4. §13: add the three items brief_task2 instructs (password-reset emails, Google sign-in, two parents per family)?
5. Video: keep the SDG pills + closing SDG narration line, or drop them?
6. Video: is your cloned voice approved for the submission video?
7. Does the submission want any mention of the AI tooling (Claude Code / Antigravity / Hermes) in the build process?
8. Confirm the two judge-facing links: the live dashboard and the `v0.3.3-beta` release are what judges should open.

---

## H. Hany's answers (10 Dec) — applied

1. **Task split confirmed from the PR history** — #18 "task2: parent dashboard, login/accounts, settings, and Egyptian Arabic" = **Mohamed Walid**; #17 "task3: redesign browser UI, add ledger sidebar, study new-tab page, RTL" = **Maram Alayoubi**; #12 "Task 1 + Task 4" = Hany. §12 updated to the named split; Word doc rebuilt (commit `660ab24`).
2. **Full Claude Code history checked** — every one of the 14 commits touching `agent/aegis/config/` is Hany's (Dec 5–9, `git log --all`); the logs show the "academic teammate" was only a plan-stage idea from the 5 Dec brief that never materialised, and the 48 tips were drafted in parallel implementer worktrees under Hany's direction (7 Dec). §12 now attributes the rules/texts and the labelled test set to Hany. **Known gap kept honest:** ADR-32 calls the alert-template wording "placeholder until reviewed" — no native-speaker review ever happened; the proposal claims "cited", never "reviewed".
3. **Task-2 remainder ships 10 Dec** — re-verify the live dashboard after it lands, before the judges open the links (Q8).
4. **Q4 explained** (the three brief-mandated next-step items); awaiting Hany's yes/no. Verified none of the three exists in the dashboard today (`AuthScreen.jsx` has no password-reset or Google-sign-in flow).
5. **SDG dropped from the video (v6)** — pills removed from `Intro.tsx` + `Outro.tsx`; `s10_outro` re-recorded as "Aegis Browser. Protects without spying." (2.745 s, whisper alignment 100% — the old 50% "UN SDG" anomaly is gone; worst video alignment improved 50% → 83%); timings rebuilt (17 scenes, 294.5 s, TOTAL_FRAMES 8834) and captions regenerated (89 cues); gates green (tsc, forbidden phrases, ducking 17 windows / 34 keys strictly increasing). **v6 artifact: 294.485 s, 39,288,273 B, h264 1920×1080@30 + aac, decode-clean, mean −21.4 dB / max −3.9 dB.** Frame QA at t = 3.0 / 288 / 291 / 293.5 s: zero SDG mentions anywhere; outro caption reads "Aegis Browser."; the final card's credit line (Hany · Maram · Mohamed) matches §12. Proposal §11 (SDG fit) untouched — the question was video-only.
6. **Voice approved.** 7. **No AI-tool credit in the proposal.** 8. **Links verified live 10 Dec:** dashboard HTTP 200 (1.3 s); `v0.3.3-beta` carries all five assets (Windows setup.exe 105,110,794 B + zip 148,473,247 B, Linux .deb 100,835,688 B + tar.xz 100,981,248 B, SHA256SUMS 382 B).