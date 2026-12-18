from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Document:
    document_id: str
    title: str = ""
    phase: str = ""
    revision: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"document_id": self.document_id, "title": self.title, "phase": self.phase,
                "revision": self.revision, "metadata": dict(self.metadata)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Document":
        return cls(**data)
