from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Instrument:
    tag: str
    instrument_type: str = ""
    variable: str = ""
    service: str = ""
    subsystem: str = ""
    attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"tag": self.tag, "instrument_type": self.instrument_type, "variable": self.variable,
                "service": self.service, "subsystem": self.subsystem, "attributes": dict(self.attributes)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Instrument":
        return cls(**data)
