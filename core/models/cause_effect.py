"""Dependency-free Cause & Effect matrix data contracts."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from core.models.decision import Decision


@dataclass
class CauseEffectRow:
    cause_tag: str
    cause_type: Literal["alarm", "trip"]
    effect: str
    logic: Literal["AND", "OR", "2oo3"]
    sil: int | None = None
    needs_review: bool = False
    decisions: list[Decision] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cause_tag": self.cause_tag,
            "cause_type": self.cause_type,
            "effect": self.effect,
            "logic": self.logic,
            "sil": self.sil,
            "needs_review": self.needs_review,
            "decisions": [decision.to_dict() for decision in self.decisions],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CauseEffectRow":
        values = dict(data)
        values["decisions"] = [
            item if isinstance(item, Decision) else Decision.from_dict(item)
            for item in values.get("decisions", [])
        ]
        return cls(**values)


@dataclass
class CauseEffectMatrix:
    rows: list[CauseEffectRow] = field(default_factory=list)
    generated_from: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rows": [row.to_dict() for row in self.rows],
            "generated_from": list(self.generated_from),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CauseEffectMatrix":
        return cls(
            rows=[
                item if isinstance(item, CauseEffectRow) else CauseEffectRow.from_dict(item)
                for item in data.get("rows", [])
            ],
            generated_from=list(data.get("generated_from", [])),
        )
