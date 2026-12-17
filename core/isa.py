"""ISA-5.1 tag patterns and normalized tag records."""
from __future__ import annotations
import re
from dataclasses import dataclass
from typing import Optional

TAG_RE = re.compile(
    r"^(?:(?P<unit>\d{1,3})-)?(?P<letters>[A-Z]{2,5})[-_ ]?(?P<loop>\d{2,5})(?P<suffix>[A-Z])?$"
)

ISA_FIRST = {
    "P": "Pressure", "F": "Flow", "T": "Temperature", "L": "Level",
    "A": "Analyzer", "V": "Vibration", "Z": "Position", "I": "Current",
    "E": "Voltage", "S": "Speed", "W": "Weight", "Q": "Quantity",
    "J": "Power", "K": "Time", "M": "Moisture", "N": "Torque",
}

ISA_TYPE = {
    "T": ("Transmitter", "AI", "4-20mA + HART"),
    "I": ("Indicator", "Local", "Gauge"),
    "E": ("Element/Sensor", "AI", "RTD/TC"),
    "S": ("Switch", "DI", "Dry Contact"),
    "C": ("Controller", "AO", "4-20mA"),
    "V": ("Control Valve", "AO", "4-20mA / Pneumatic"),
    "Y": ("Relay/Compute", "DO", "24VDC"),
    "A": ("Alarm", "DI", "Soft"),
    "G": ("Gauge/Glass", "Local", "Direct"),
    "H": ("High", "DI", "Trip"),
    "L": ("Low", "DI", "Trip"),
}


ISA_FIRST = {
    "P": "Pressure", "F": "Flow", "T": "Temperature", "L": "Level",
    "A": "Analyzer", "V": "Vibration", "Z": "Position", "I": "Current",
    "E": "Voltage", "S": "Speed", "W": "Weight", "Q": "Quantity",
    "J": "Power", "K": "Time", "M": "Moisture", "N": "Torque",
}

ISA_TYPE = {
    "T": ("Transmitter", "AI", "4-20mA + HART"),
    "I": ("Indicator", "Local", "Gauge"),
    "E": ("Element/Sensor", "AI", "RTD/TC"),
    "S": ("Switch", "DI", "Dry Contact"),
    "C": ("Controller", "AO", "4-20mA"),
    "V": ("Control Valve", "AO", "4-20mA / Pneumatic"),
    "Y": ("Relay/Compute", "DO", "24VDC"),
    "A": ("Alarm", "DI", "Soft"),
    "G": ("Gauge/Glass", "Local", "Direct"),
    "H": ("High", "DI", "Trip"),
    "L": ("Low", "DI", "Trip"),
}

@dataclass
class TagRecord:
    tag: str
    variable: str
    instrument_type: str
    io_type: str
    signal: str
    page: int
    cx: float
    cy: float
    radius: float
    confidence: float
    source: str = "ocr"  # ocr | vector
