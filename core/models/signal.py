from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Signal:
    kind: str
    protocol: str = ""
    subsystem: str = ""
    channels: list[str] = field(default_factory=list)
    parameters: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "protocol": self.protocol, "subsystem": self.subsystem,
                "channels": list(self.channels), "parameters": dict(self.parameters)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Signal":
        return cls(**data)
