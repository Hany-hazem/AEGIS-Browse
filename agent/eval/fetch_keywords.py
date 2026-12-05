"""Downloads the public keyword lists, pinned to exact commits, into agent/eval/keywords/ (gitignored).
    cd agent && uv run python eval/fetch_keywords.py [--sizes-only]

The lists are never committed (licenses vary: GPL-2, CC BY-NC-SA, research-only); the browser/demo build bakes them
from here. Text and CSV only: never pickles or code from these repos. Writes keywords/MANIFEST.json (url, bytes, sha256)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import httpx

OUT = Path(__file__).resolve().parent / "keywords"
GH = "https://raw.githubusercontent.com"
LD = f"{GH}/LDNOOBW/List-of-Dirty-Naughty-Obscene-and-Otherwise-Bad-Words/5faf2ba42d7b1c0977169ec3611df25a3c08eb13"
E2 = f"{GH}/e2guardian/e2guardian/8863dfdff001dff9850847161a187771ec66b0be/configs/lists/phraselists/ukenglish"
AB = f"{GH}/abaron/bad-words/eae672d2647331676973488ca014349837414b56/en"
HL = f"{GH}/valeriobasile/hurtlex/d4d5cf1199c09868486f978fcea58af0e8936a1e/lexica"
SR = (f"{GH}/danielmlow/construct-tracker/29ef0cfdd166ff5fb1cfe9057718f727d66b7d01/src/construct_tracker/data/"
      "lexicons/suicide_risk_lexicon_v1-0")
E2_FILES = ["adult/weighted", "badwords/banned", "badwords/weighted", "chat/weighted", "drugadvocacy/weighted",
            "gambling/banned", "gambling/weighted", "games/weighted", "goodphrases/weighted", "goodphrases/weighted_news",
            "gore/weighted", "illegaldrugs/weighted", "intolerance/weighted", "kidstimewasting/weighted",
            "nudism/weighted", "personals/weighted", "pornography/banned", "pornography/weighted", "proxies/weighted",
            "violence/weighted", "warezhacking/weighted", "weapons/weighted"]

# (local path, url, language, license)
SOURCES = [
    ("ldnoobw/en.txt", f"{LD}/en", "en", "CC BY 4.0"),
    ("ldnoobw/ar.txt", f"{LD}/ar", "ar", "CC BY 4.0"),
    ("surge/profanity_en.csv",
     f"{GH}/fullfacing/profanity/77dabf36454fd9b0f85c777c2808d416bc41f797/profanity_en.csv", "en", "MIT (Surge AI)"),
    ("zacanger/words.json", f"{GH}/zacanger/profane-words/5640f4b87c2bc1f47996637c4670facaefefc1b6/words.json",
     "en", "WTFPL"),
    *[(f"e2guardian/{f.replace('/', '__')}.txt", f"{E2}/{f}", "en", "GPL-2.0") for f in E2_FILES],
    *[(f"abaron/{n}", f"{AB}/{n}", "en", "MIT") for n in
      ("en.spam.txt", "en.harassment.txt", "en.hate_speech.txt", "en.profanity.txt", "en.sexual.txt", "en.violence.txt")],
    ("mubarak2017/ObsceneWords.txt", "https://alt.qcri.org/~hmubarak/offensive/ObsceneWords.txt", "ar",
     "free for research (no file license); cite Mubarak, Darwish & Magdy, ALW 2017"),
    ("hurtlex/hurtlex_AR.tsv", f"{HL}/AR/1.2/hurtlex_AR.tsv", "ar", "CC BY-NC-SA 4.0"),
    ("hurtlex/hurtlex_EN.tsv", f"{HL}/EN/1.2/hurtlex_EN.tsv", "en", "CC BY-NC-SA 4.0"),
    ("suicide_risk/lexicon_validated.csv", f"{SR}/suicide_risk_lexicon_validated_24-08-02T21-27-35.csv", "en",
     "Apache-2.0"),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes-only", action="store_true")
    a = ap.parse_args()
    manifest, total = [], 0
    with httpx.Client(timeout=60, follow_redirects=True) as c:
        for path, url, lang, lic in SOURCES:
            if a.sizes_only:
                n = int(c.head(url).headers.get("content-length", 0))
                total += n
                print(f"{n:>9,}  {path}")
                continue
            r = c.get(url)
            r.raise_for_status()
            dest = OUT / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.content)
            total += len(r.content)
            manifest.append({"path": path, "url": url, "lang": lang, "license": lic, "bytes": len(r.content),
                             "sha256": hashlib.sha256(r.content).hexdigest()})
    if not a.sizes_only:
        (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"total {total:,} bytes ({total / 1e6:.2f} MB) in {len(SOURCES)} files")


if __name__ == "__main__":
    main()
