"""Build extension/lists/ut1/ from the UT1 blacklists (Université Toulouse Capitole, CC BY-SA 4.0).

    python3 extension/tools/build_ut1.py <folder with the unpacked UT1 categories>

Small categories ship as sorted domain lists. The adult list (about 4.6 million domains) ships as a Bloom filter,
because a plain list that size would take hundreds of MB in the background page. The hash must match bloomHas() in
extension/shared/lib.js (32-bit FNV-1a, double hashing).
"""
import hashlib, json, math, re, sys, time
from pathlib import Path

# UT1 folder -> AEGIS category (the names categories.yaml and the help screens use)
LISTS = {"gambling": "gambling", "dating": "dating", "drogue": "drugs", "phishing": "phishing"}
BLOOM = ("adult", "sexual", 1e-5)
VALID = re.compile(r"^[a-z0-9.-]+\.[a-z0-9-]+$")
OUT = Path(__file__).resolve().parent.parent / "lists" / "ut1"


def domains(folder: Path) -> list[str]:
    out = set()
    for line in (folder / "domains").read_text(errors="ignore").splitlines():
        d = line.strip().lower().removeprefix("www.")
        if VALID.match(d):
            out.add(d)
    return sorted(out)


def fnv(s: str, seed: int) -> int:
    h = seed
    for b in s.encode("ascii"):
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h


def positions(s: str, m: int, k: int):
    h1, h2 = fnv(s, 2166136261), fnv(s, 0x5BD1E995) | 1
    return [((h1 + i * h2) & 0xFFFFFFFF) % m for i in range(k)]


def bloom(items: list[str], p: float) -> tuple[bytearray, int, int]:
    m = math.ceil(-len(items) * math.log(p) / math.log(2) ** 2)
    k = max(1, round(m / len(items) * math.log(2)))
    bits = bytearray((m + 7) // 8)
    for d in items:
        for x in positions(d, m, k):
            bits[x >> 3] |= 1 << (x & 7)
    return bits, m, k


def main(src: Path) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    meta = {"source": "UT1 blacklists, Université Toulouse Capitole (dsi.ut-capitole.fr/blacklists), CC BY-SA 4.0",
            "built": time.strftime("%Y-%m-%d"), "lists": {}, "bloom": {}}
    for folder, cat in LISTS.items():
        ds = domains(next(src.rglob(folder)))
        (OUT / f"{cat}.txt").write_text("\n".join(ds) + "\n")
        meta["lists"][cat] = {"file": f"{cat}.txt", "count": len(ds)}
    folder, cat, p = BLOOM
    ds = domains(next(src.rglob(folder)))
    bits, m, k = bloom(ds, p)
    (OUT / f"{cat}.bloom").write_bytes(bits)
    meta["bloom"][cat] = {"file": f"{cat}.bloom", "count": len(ds), "m": m, "k": k, "p": p,
                          "sha256": hashlib.sha256(bits).hexdigest(), "check": ds[:: max(1, len(ds) // 20)][:20]}
    (OUT / "ut1.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({c: v["count"] for c, v in {**meta["lists"], **meta["bloom"]}.items()}))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 extension/tools/build_ut1.py <ut1 folder>")
    main(Path(sys.argv[1]))
