import json

import pytest

from core.models import Cable, Decision, Document, Hookup, Instrument, Signal


@pytest.mark.parametrize("model", [
    Instrument("PT-101", "PT", "Pressure", "Feed", "DCS", {"unit": "bar"}),
    Signal("AI", "4-20mA HART", "DCS", ["AI"], {"range": [0, 10]}),
    Cable("CBL-101", "1P x 1.5mm2", 2, 1, "overall", "Field", "JB"),
    Hookup("PT-101", "pressure", ["SS316"], {"process": "1/2 NPT"}),
    Document("PID-001", "P&ID", "Design", "A", {"unit": "100"}),
    Decision("SIG-001", {"tag": "PT-101"}, {"kind": "AI"}, ["mapped"], 1.0),
])
def test_model_json_round_trip(model):
    encoded = json.dumps(model.to_dict())
    decoded = json.loads(encoded)
    assert type(model).from_dict(decoded) == model
