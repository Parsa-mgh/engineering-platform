from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Decision:
    rule_id: str
    inputs: dict[str, Any]
    output: dict[str, Any]
    evidence: list[str]
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {"rule_id": self.rule_id, "inputs": dict(self.inputs), "output": dict(self.output),
                "evidence": list(self.evidence), "confidence": self.confidence}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Decision":
        return cls(**data)
