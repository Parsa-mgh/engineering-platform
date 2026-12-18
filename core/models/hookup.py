from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Hookup:
    tag: str
    hookup_type: str = ""
    materials: list[str] = field(default_factory=list)
    connections: dict[str, Any] = field(default_factory=dict)
    attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"tag": self.tag, "hookup_type": self.hookup_type, "materials": list(self.materials),
                "connections": dict(self.connections), "attributes": dict(self.attributes)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Hookup":
        return cls(**data)
