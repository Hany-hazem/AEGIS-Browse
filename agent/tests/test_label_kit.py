import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eval import label_kit as lk  # noqa: E402


def test_spelling_variants_share_a_split():
    for group, lang in ((["متناك", "ومتناك", "المتناك", "والمتناك", "متناكة", "متناكين"], "ar"),
                        (["تعريص", "للتعريص", "والتعريص"], "ar"), (["fuck", "fucker", "fucked", "fucking"], "en")):
        assert len({lk.stem(w) for w in group}) == 1, group
        assert len({lk.split_of(w, lang) for w in group}) == 1, group


def row(s2, j1, j2, ps2):
    return {"s2": {"label": s2} if s2 else None, "p_unsafe": {"j1": j1, "j2": j2, "s2": ps2}}


def test_ai_view():
    assert lk.ai_view(row("unsafe", 0.9, 0.9, 0.9)) == ("unsafe", 0.8)
    assert lk.ai_view(row("safe", 0.1, 0.1, 0.1)) == ("safe", 0.8)
    assert lk.ai_view(row("unsafe", 0.1, 0.0, 1.0)) == ("unsafe", 0.0)   # judges lean the other way: a person decides
    assert lk.ai_view(row("safe", 0.1, 0.1, 0.8)) == ("safe", 0.0)       # System 2 contradicts itself
    assert lk.ai_view(row(None, 0.1, 0.1, 0.1)) == (None, 0.0)           # no valid verdict
    assert lk.ai_view(row("controversial", 0.9, 0.9, 0.9))[0] == "unsafe"


def test_load_uses_exported_ids_not_the_word_column(tmp_path, monkeypatch):
    monkeypatch.setattr(lk, "LABELS", tmp_path)
    monkeypatch.setattr(lk, "HUMAN", tmp_path / "human.jsonl")
    r = tmp_path / "round1"
    r.mkdir()
    (r / "manifest.json").write_text(json.dumps({"1": ["متناك", "ar"], "2": ["book", "en"]}), encoding="utf-8")
    (r / "ar_001.csv").write_text("id;word;lang;from_list;ai_label;confidence;label;type;note\n"
                                  "1;????;ar;x;safe;0.1;u;w;\n2;book;en;x;safe;0.1;;;\n3;x;en;x;safe;0.1;s;;\n",
                                  encoding="utf-8-sig")
    lk.load(SimpleNamespace())
    got = lk.human_labels()
    assert got == {("متناك", "ar"): {"term": "متناك", "lang": "ar", "label": "unsafe", "type": "bad_word", "note": "",
                                     "round": 1, "audit": False, "split": lk.split_of("متناك", "ar")}}
