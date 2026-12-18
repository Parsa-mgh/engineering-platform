from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Cable:
    tag: str
    cable_type: str = ""
    cores: int = 0
    pairs: int = 0
    shielding: str = ""
    from_location: str = ""
    to_location: str = ""
    attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"tag": self.tag, "cable_type": self.cable_type, "cores": self.cores, "pairs": self.pairs,
                "shielding": self.shielding, "from_location": self.from_location,
                "to_location": self.to_location, "attributes": dict(self.attributes)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Cable":
        return cls(**data)
