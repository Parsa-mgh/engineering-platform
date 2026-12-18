from __future__ import annotations

from typing import Any

from .instrument import Instrument


def instrument_from_extracted(tag_dict: dict[str, Any]) -> Instrument:
    """Adapt an extracted tag record without inferring missing engineering facts."""
    tag = str(tag_dict.get("tag", tag_dict.get("text", ""))).strip()
    if not tag:
        raise ValueError("Extracted instrument record must contain tag or text")
    return Instrument(
        tag=tag,
        instrument_type=str(tag_dict.get("instrument_type", tag_dict.get("type", ""))).upper(),
        variable=str(tag_dict.get("variable", "")),
        service=str(tag_dict.get("service", "")),
        subsystem=str(tag_dict.get("subsystem", "")),
        attributes={key: value for key, value in tag_dict.items()
                    if key not in {"tag", "text", "instrument_type", "type", "variable", "service", "subsystem"}},
    )
