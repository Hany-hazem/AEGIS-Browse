"""ADR-02: every committed example in contracts/examples validates against the Pydantic model it documents."""
import json
from pathlib import Path

import pytest

from aegis import contracts as C

EX = Path(__file__).resolve().parents[2] / "contracts" / "examples"
MODELS = {"classify.request": C.ClassifyRequest, "classify.block": C.ClassifyResponse,
          "classify.fail_closed": C.ClassifyResponse, "report.request": C.DailyReport, "report.ack": C.ReportAck,
          "stats.week": C.Stats, "digest.week.template": C.Digest, "ledger": C.Ledger,
          "device_config": C.DeviceConfig, "health": C.Health, "digest.week": C.Digest, "parent.ledger": C.Ledger,
          "alerts": C.Alerts, "alert.evidence": C.AlertEvidence, "vault.release.request": C.VaultRelease,
          "ledger.note.request": C.TeenNote, "pair.confirm.request": C.PairConfirm, "settings.get": C.Settings,
          "settings.put.request": C.Settings, "ask.request": C.AskRequest, "ask.answer": C.AskResponse}
# small {ok,...}-style replies with no response model: the example file is their documentation
UNMODELLED = {"error.422", "error.429", "pair.start", "pair.status", "pair.confirm", "settings.put", "vault.release",
              "ledger.note", "ask.unavailable"}


@pytest.mark.parametrize("name", sorted(MODELS))
def test_example_validates(name):
    MODELS[name].model_validate(json.loads((EX / f"{name}.json").read_text(encoding="utf-8")))


def test_every_example_is_checked():
    assert {p.stem for p in EX.glob("*.json")} - UNMODELLED == set(MODELS)
