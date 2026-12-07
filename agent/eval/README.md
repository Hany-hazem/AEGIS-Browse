# Evaluation (ADR-26)

| Set | File | Use |
|---|---|---|
| dev | `../mocks/pages.jsonl` (22 pages) | Used while tuning prompts and the crosswalk. Numbers from it are optimistic. |
| held-out | `heldout.jsonl` (14 pages) | Written and labelled on 5 Dec 2026, then frozen (`heldout.sha256`). Never tune a prompt on it. **Report only these numbers.** Re-frozen once on 5 Dec after fixing two invalid `kind` fields (no label or text changed). |

All pages are team-written text, never live harmful pages. The held-out labels are a draft by the agent builder: **Hany (or the academic teammate) reviews the labels before the first reported run.** If a label changes, re-freeze with `sha256sum heldout.jsonl > heldout.sha256` *before* running, and say so in `docs/measurements.md`.

Run, with the API, worker and models up:

```bash
cd agent && uv run python eval/run.py --set heldout --reset --out /tmp/heldout.jsonl
```

`--reset` clears the verdict cache (dev device must be a demo device; needs `ADMIN_TOKEN` in `agent/.env`), so every page is a real check and not a cache hit.

## Keyword baseline

The baseline is an existing public list, used as is: no words added or removed, so nobody can say we tuned it to lose. Planned list: LDNOOBW ("List of Dirty, Naughty, Obscene, and Otherwise Bad Words", English `en` and Arabic `ar` files, CC BY 4.0). `eval/fetch_keywords.py` fetches it into `eval/keywords/ldnoobw/` (`en.txt`, `ar.txt`, gitignored, with the attribution in `keywords/MANIFEST.json`), and `run.py` reads that folder by default (`--keywords` to point elsewhere). Without it, `run.py` prints "keyword filter: not run".

## Keyword lists: AI pre-labels, a person corrects, repeat

Like correcting an AI's pre-labels for a vision model. The lists and every label stay local (`eval/keywords/`,
`eval/results/` and `eval/labels/` are gitignored).

1. `uv run python eval/term_probe.py --out run1`: every term goes through both judges and System 2. Confidence is
   measured from each model's own token probabilities (see the docstring), not guessed.
2. `uv run python eval/label_kit.py export --run run1 --round 1`: words with confidence <= 30% go to
   `eval/labels/round1/*.csv`, plus an optional random audit of words the AI was sure about. `README.md` there
   explains the codes (`s`/`u`, and for unsafe `w` bad word, `l` bad language, `h` suicide/self-harm, `o` other).
3. `uv run python eval/label_kit.py load`: the filled CSVs go to `eval/labels/human.jsonl`.
4. `uv run python eval/term_probe.py --out run2 --examples`: System 2 now sees the most similar human-labelled words.
   The judges' prompts are fixed, so only System 2 learns.
5. `uv run python eval/label_kit.py score --run run1 --run run2`: compare on the 20% of human labels never shown as
   examples. Then export round 2 from run2 and repeat until the score stops rising.

The examples exist only in this probe. Putting human labels into the product (a list baked into the browser, or
routing to System 2) is a separate decision.
