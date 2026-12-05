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

The baseline is an existing public list, used as is: no words added or removed, so nobody can say we tuned it to lose. Planned list: LDNOOBW ("List of Dirty, Naughty, Obscene, and Otherwise Bad Words", English `en` and Arabic `ar` files, CC BY 4.0). It is not in the repo yet: downloading it needs Hany's OK. Once approved, save the two files as `eval/keywords/en.txt` and `eval/keywords/ar.txt` with the attribution. Until then `run.py` prints "keyword filter: not run".
