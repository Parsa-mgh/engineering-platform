"""Small helpers shared by stdlib dataclass model serializers."""
from __future__ import annotations

from dataclasses import asdict
from typing import Any, TypeVar

T = TypeVar("T")


def dataclass_to_dict(instance: Any) -> dict[str, Any]:
    return asdict(instance)
