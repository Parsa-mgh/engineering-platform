"""Central, immutable configuration for Scan2CAD thresholds."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path

REFERENCE_KINDS = ("dxf_template", "standard", "design_basis", "other")
PROJECT_REFERENCE_MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024
PROJECT_REFERENCES_SUBDIR = "references"
APP_VERSION = "0.14.0"
# Documented source-image floor reported by diagnostics; not an OCR pipeline gate.
MINIMUM_INPUT_DPI = 340
SQLITE_PRAGMAS = (
    "journal_mode=WAL",
    "synchronous=NORMAL",
    "busy_timeout=5000",
    "foreign_keys=ON",
)
DEFAULT_PID_STORAGE_DIR = str(Path.home() / ".local" / "share" / "engineering-platform")


def project_references_directory(project_id: str) -> Path:
    """Return an external per-project reference directory; never place uploads in the repo."""
    if not project_id or Path(project_id).name != project_id or "/" in project_id or "\\" in project_id:
        raise ValueError("Invalid project ID")
    storage_root = Path(os.getenv("PID_STORAGE_DIR", DEFAULT_PID_STORAGE_DIR)).expanduser().resolve()
    repository_root = Path(__file__).resolve().parents[1]
    if storage_root == repository_root or repository_root in storage_root.parents:
        raise ValueError("PID_STORAGE_DIR must be outside the repository")
    directory = (storage_root / "projects" / project_id / PROJECT_REFERENCES_SUBDIR).resolve()
    if storage_root not in directory.parents:
        raise ValueError("Reference storage path escapes PID_STORAGE_DIR")
    return directory



@dataclass(frozen=True)
class Config:
    dpi: int = 300
    px_per_mm: float = 0.0847

    # LSD detection and subsequent solid/dashed classification.
    min_line_len_px: float = 15.0
    classify_min_line_len_px: float = 25.0
    line_merge_tol_px: float = 4.0
    line_merge_gap_factor: float = 12.0

    dash_duty_min: float = 0.15
    dash_duty_max: float = 0.75
    dash_min_runs: int = 3

    # Hough circle detection. Values are scaled by dpi / 300 where applicable.
    hough_blur_sigma: float = 1.2
    bubble_r_min: int = 11
    bubble_r_max: int = 45
    hough_dp: float = 1.2
    hough_min_dist: int = 28
    hough_param1: int = 120
    hough_param2: int = 26

    # OCR crop dimensions are full width/height relative to bubble radius.
    ocr_window_w_factor: float = 4.0
    ocr_window_h_factor: float = 1.2
    ocr_psm: int = 7
    ocr_whitelist: str = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_/"

    # OCR crops are enlarged to this minimum height (300-DPI reference).
    # At lower rendering DPI the target scales proportionally.
    ocr_min_crop_height_px: float = 80.0
    # White border on each side as a fraction of the native crop height.
    ocr_padding_factor: float = 0.5
    ocr_try_otsu_variant: bool = True
    ocr_try_original_fallback: bool = True
    # Deterministic bounded deskew sweep for padded, upscaled tag crops.
    ocr_rotation_angles_deg: tuple[int, ...] = tuple(range(-15, 16, 3))

    # Free-text region detection and OCR.
    text_aspect_min: float = 1.5
    text_aspect_max: float = 12.0
    text_height_min_px: float = 8.0
    text_height_max_px: float = 40.0
    text_area_min_px: float = 6.0
    text_area_max_ratio: float = 0.95
    text_merge_gap_factor: float = 1.5
    text_baseline_tolerance_factor: float = 0.75
    text_ocr_padding_factor: float = 0.15
    text_region_horizontal_padding_factor: float = 0.1
    text_ocr_psm: int = 7
    text_ocr_whitelist: str = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_/.\\\"' "


DEFAULT = Config()

# Vector PDF extraction geometry; additive and independent of RULES/RENDER.
VECTOR = {
    "bubble_min_pt": 29.0, "bubble_max_pt": 37.0,
    "bubble_square_delta_pt": 2.0, "merge_tolerance_pt": 2.0,
    "glyph_height_min_pt": 5.5, "glyph_height_max_pt": 9.5,
    "glyph_width_min_pt": 0.2, "glyph_width_max_pt": 7.5,
    "row_y_tolerance_pt": 2.5, "feature_tolerance": 0.12,
    "feature_bar_min": 0.25,
}


# PDF extraction bridge policy. Patterns and limits live here, not in the bridge.
EXTRACTION = {
    "SOURCE_KINDS": {"vector": "vector", "raster": "raster", "none": "none"},
    "MIN_TAG_LENGTH": 4,
    "MAX_TAG_LENGTH": 32,
    "TAG_PATTERN": r"^(?:(?P<unit>\d{1,3})-)?(?P<letters>[A-Z]{2,5})[-_ ]?(?P<loop>\d{2,6})(?P<suffix>[A-Z])?$",
    "SERVICE_KEYWORDS": {
        "pressure": "Pressure",
        "flow": "Flow",
        "temperature": "Temperature",
        "level": "Level",
        "vibration": "Vibration",
        "density": "Density",
        "conductivity": "Conductivity",
        "ph": "pH",
        "speed": "Speed",
        "power": "Power",
        "differential pressure": "Differential Pressure",
    },
    "EQUIPMENT_PREFIXES": ("P", "PU", "V", "XV", "TK", "M", "E", "C", "K"),
    "LINE_PREFIXES": ("P", "CW", "FW", "IA", "PA", "FG", "N2", "STEAM"),
    "EQUIPMENT_PATTERN": r"\b(?P<prefix>[A-Z]{1,3})-\d{2,5}[A-Z]?\b",
    "LINE_PATTERN": r"\b\d{1,3}\s*\"?-?(?P<prefix>[A-Z]{1,5})-\d{2,5}(?:-[A-Z0-9]+){0,3}\b",
    "MAX_TAGS_PER_DOCUMENT": 5000,
}

# Document title taxonomy. Ordered patterns use first-match semantics.
TAXONOMY = {
    "SECTIONS": [
        {"code": "TEL", "name_en": "Telecom", "name_fa": "مخابرات", "order": 1},
        {"code": "ELE", "name_en": "Electrical", "name_fa": "برق", "order": 2},
        {"code": "INS", "name_en": "Instrumentation", "name_fa": "ابزار دقیق", "order": 3},
        {"code": "FG", "name_en": "Fire & Gas", "name_fa": "آتش و گاز", "order": 4},
        {"code": "PID", "name_en": "P&ID-UFD Inputs", "name_fa": "ورودی P&ID-UFD", "order": 5},
        {"code": "HVAC", "name_en": "HVAC", "name_fa": "HVAC", "order": 6},
        {"code": "CIV", "name_en": "Civil", "name_fa": "عمران", "order": 7},
        {"code": "PROC", "name_en": "Procurement-MTO", "name_fa": "تدارکات و MTO", "order": 8},
        {"code": "GEN", "name_en": "General", "name_fa": "عمومی", "order": 9},
    ],
    "DISCIPLINE_PATTERNS": [
        {"code": "TEL", "regex": r"telecom|telephone|pa\s*/?\s*ga|public address|cctv|\blan\b|fiber|optic|network|paging|intercom|radio|structured cabling"},
        {"code": "FG", "regex": r"fire|gas detection|ig-?55|spray|deluge|hydrant|smoke|heat detector|flame|mimic|evacuation|f&g|fgs|firefighting|fire water"},
        {"code": "INS", "regex": r"instrument|loop sketch|hook-?up|junction box|\bjb\b|orifice|transmitter|analyzer|positioner|\bdcs\b|\besd\b|control system|logic diagram|cause (and|&) effect|alarm and trip|rotameter|local indicator|on-?off valve|solenoid|tank gauging|metering|\bio\b|i/o|interconnection|instrument air"},
        {"code": "ELE", "regex": r"electrical|single line|lighting|lightning|earthing|grounding|power layout|load list|cable list|\bups\b|distribution panel|motor|switchgear|transformer|small power|substation|battery|cathodic|heat tracing|power cable|panel schedule|generator"},
        {"code": "HVAC", "regex": r"hvac|air condition|ventilation|chiller|duct"},
        {"code": "CIV", "regex": r"civil|foundation|structural|architect|building|road|drainage|sewer|furniture|ceiling|floor plan|plot plan|earthwork|concrete|steel structure"},
        {"code": "PID", "regex": r"p&id|p and id|utility flow|auxiliary flow|process flow|\bpfd\b|\bufd\b|\bafd\b|flow diagram"},
        {"code": "PROC", "regex": r"\bmto\b|material requisition|^\s*mr\b|\bmr for\b|bulk material|piping material|valve list|line list|equipment list"},
    ],
    "PREPARABLE": [
        {"class": "Instrument Index", "regex": r"^instrument list"},
        {"class": "IO List", "regex": r"\bio list|i/o list"},
        {"class": "Cable Schedule", "regex": r"cable schedule"},
        {"class": "Cause & Effect", "regex": r"cause (and|&) effect"},
        {"class": "Alarm & Trip List", "regex": r"alarm and trip"},
        {"class": "Line/Equipment List", "regex": r"line list|equipment list|valve list"},
        {"class": "MTO", "regex": r"\bmto\b"},
        {"class": "Device List", "regex": r"device list"},
        {"class": "Cable List", "regex": r"cable list"},
        {"class": "Load List", "regex": r"load list"},
        {"class": "Cable Drum Allocation", "regex": r"drum allocation"},
        {"class": "Loop Sketch", "regex": r"loop sketch"},
        {"class": "Hook-Up", "regex": r"hook-?up"},
    ],
    "PRECEDENCE": {
        "Cause & Effect": "L2 Functional",
        "Instrument Index": "L3 Detailed Design",
        "IO List": "L3 Detailed Design",
        "Cable Schedule": "L3 Detailed Design",
        "Alarm & Trip List": "L3 Detailed Design",
        "Device List": "L3 Detailed Design",
        "Cable List": "L3 Detailed Design",
        "Line/Equipment List": "L3 Detailed Design",
        "Load List": "L3 Detailed Design",
        "Loop Sketch": "L3 Detailed Design",
        "Hook-Up": "L3 Detailed Design",
        "MTO": "L5 Procurement",
        "Cable Drum Allocation": "L5 Procurement",
    },
    "SCOPE_STRIP": [
        r"\bfor\s+(unit|sub|pib|ccb|c1c2|fs|bd|process units?)[^,;]*",
        r"\b(unit|sub|pib|ccb)\s*[- ]?\d+[a-z0-9/\-]*",
        r"\b(unit|sub|pib|ccb)\b",
    ],
    "UNIT_PATTERN": r"\b(Unit\s*\d+[A-Za-z0-9/\-]*|SUB-\d+|PIB-\d+|CCB-?\d*|C1C2)\b",
    "CLEAN_TITLE_PATTERN": r"[^a-z0-9&/ ]",
    "WHITESPACE_PATTERN": r"\s+",
}

# Generic platform-authored document families; section semantics are shared with TAXONOMY.
_DOC_FAMILY_SPECS = [
  [
    "TEL",
    "Telecom Layout",
    "جانمایی مخابرات",
    "",
    "Design basis, plot plan"
  ],
  [
    "TEL",
    "Telecom Cable Routing Layout",
    "مسیرگذاری کابل مخابرات",
    "Cable List",
    "Plot plan, cable list"
  ],
  [
    "TEL",
    "PA/GA System Layout",
    "جانمایی سیستم پیجینگ و آژیر عمومی",
    "",
    "Plot plan, PA/GA philosophy"
  ],
  [
    "TEL",
    "CCTV System Layout",
    "جانمایی دوربین مداربسته",
    "",
    "Plot plan, security philosophy"
  ],
  [
    "TEL",
    "Telephone System Layout",
    "جانمایی سیستم تلفن",
    "",
    "Plot plan, telecom philosophy"
  ],
  [
    "TEL",
    "LAN/Structured Cabling Layout",
    "جانمایی شبکه و کابل‌کشی ساخت‌یافته",
    "",
    "Plot plan, network architecture"
  ],
  [
    "TEL",
    "Telecom Load List",
    "فهرست بار مخابرات",
    "Load List",
    "Equipment list, datasheets"
  ],
  [
    "TEL",
    "Telecom Cable Schedule",
    "لیست کابل مخابرات",
    "Cable Schedule",
    "Cable list, routing layout"
  ],
  [
    "TEL",
    "Telecom Cable Drum Allocation",
    "تخصیص درام کابل مخابرات",
    "Cable Drum Allocation",
    "Cable schedule, drum data"
  ],
  [
    "TEL",
    "Telecom Device List",
    "فهرست تجهیزات مخابرات",
    "Device List",
    "Layouts, datasheets"
  ],
  [
    "TEL",
    "MTO for Telecom Cable",
    "مقادیر مصالح کابل مخابرات",
    "MTO",
    "Cable schedule, routing layout"
  ],
  [
    "TEL",
    "MTO for Telecom Equipment",
    "مقادیر مصالح تجهیزات مخابرات",
    "MTO",
    "Device list, datasheets"
  ],
  [
    "ELE",
    "Single Line Diagram",
    "نقشه تک‌خطی",
    "",
    "Load list, design criteria"
  ],
  [
    "ELE",
    "Power Layout",
    "جانمایی برق",
    "",
    "Plot plan, SLD"
  ],
  [
    "ELE",
    "Lighting Layout",
    "جانمایی روشنایی",
    "",
    "Plot plan, lighting criteria"
  ],
  [
    "ELE",
    "Earthing/Lightning Layout",
    "جانمایی ارت و صاعقه‌گیر",
    "",
    "Plot plan, soil resistivity"
  ],
  [
    "ELE",
    "Cable Routing Layout",
    "جانمایی مسیر کابل برق",
    "Cable List",
    "Plot plan, cable schedule"
  ],
  [
    "ELE",
    "Load List",
    "فهرست بار برق",
    "Load List",
    "Equipment list, motor datasheets"
  ],
  [
    "ELE",
    "Cable Schedule",
    "لیست کابل برق",
    "Cable Schedule",
    "SLD, load list"
  ],
  [
    "ELE",
    "Cable Drum Allocation",
    "تخصیص درام کابل برق",
    "Cable Drum Allocation",
    "Cable schedule, drum data"
  ],
  [
    "ELE",
    "Motor List",
    "فهرست موتورها",
    "",
    "Equipment list, datasheets"
  ],
  [
    "ELE",
    "Panel Schedule",
    "برنامه تابلوها",
    "",
    "SLD, load list"
  ],
  [
    "ELE",
    "Heat Tracing Layout",
    "جانمایی هیت‌تریسینگ",
    "",
    "P&ID, line list"
  ],
  [
    "ELE",
    "MTO for Electrical Bulk",
    "مقادیر مصالح برق",
    "MTO",
    "Layouts, cable schedule"
  ],
  [
    "INS",
    "P&ID",
    "نقشه لوله‌کشی و ابزار دقیق",
    "",
    "Process basis, PFD"
  ],
  [
    "INS",
    "Instrument Index",
    "فهرست ابزار دقیق",
    "Instrument Index",
    "P&ID, datasheets"
  ],
  [
    "INS",
    "IO List",
    "فهرست ورودی و خروجی",
    "IO List",
    "Instrument index, control narrative"
  ],
  [
    "INS",
    "Instrument Cable Schedule",
    "لیست کابل ابزار دقیق",
    "Cable Schedule",
    "I/O list, instrument index"
  ],
  [
    "INS",
    "Cause & Effect",
    "ماتریس علت و معلول",
    "Cause & Effect",
    "Control narrative, safety requirements"
  ],
  [
    "INS",
    "Alarm & Trip Set Point List",
    "فهرست نقاط تنظیم آلارم و تریپ",
    "Alarm & Trip List",
    "P&ID, process data"
  ],
  [
    "INS",
    "Loop Sketch",
    "اسکچ لوپ",
    "Loop Sketch",
    "Instrument index, I/O list"
  ],
  [
    "INS",
    "Instrument Hook-Up",
    "نقشه نصب ابزار دقیق",
    "Hook-Up",
    "Datasheets, piping details"
  ],
  [
    "INS",
    "Junction Box Schedule",
    "لیست ترمینال‌باکس",
    "",
    "I/O list, cable schedule"
  ],
  [
    "INS",
    "Instrument Cable Drum Allocation",
    "تخصیص درام کابل ابزار دقیق",
    "Cable Drum Allocation",
    "Cable schedule, drum data"
  ],
  [
    "INS",
    "Instrument Device List",
    "فهرست تجهیزات ابزار دقیق",
    "Device List",
    "Instrument index, datasheets"
  ],
  [
    "INS",
    "MTO for Instrument Bulk",
    "مقادیر مصالح ابزار دقیق",
    "MTO",
    "Layouts, hook-ups"
  ],
  [
    "FG",
    "Fire & Gas Detection Layout",
    "جانمایی آشکارسازی حریق و گاز",
    "",
    "Plot plan, F&G philosophy"
  ],
  [
    "FG",
    "F&G Cause & Effect",
    "ماتریس علت و معلول حریق و گاز",
    "Cause & Effect",
    "F&G philosophy, hazard study"
  ],
  [
    "FG",
    "F&G IO List",
    "فهرست ورودی و خروجی حریق و گاز",
    "IO List",
    "Device list, cause and effect"
  ],
  [
    "FG",
    "F&G Device List",
    "فهرست تجهیزات حریق و گاز",
    "Device List",
    "Layouts, detector datasheets"
  ],
  [
    "FG",
    "F&G Cable Schedule",
    "لیست کابل حریق و گاز",
    "Cable Schedule",
    "F&G I/O list, routing"
  ],
  [
    "FG",
    "Firefighting Equipment Layout",
    "جانمایی تجهیزات آتش‌نشانی",
    "",
    "Plot plan, firewater study"
  ],
  [
    "FG",
    "Fire Alarm Layout",
    "جانمایی اعلام حریق",
    "",
    "Building layout, fire alarm philosophy"
  ],
  [
    "FG",
    "MTO for F&G Bulk",
    "مقادیر مصالح حریق و گاز",
    "MTO",
    "F&G layouts, device list"
  ],
  [
    "FG",
    "F&G Cable Drum Allocation",
    "تخصیص درام کابل حریق و گاز",
    "Cable Drum Allocation",
    "F&G cable schedule, drum data"
  ],
  [
    "PID",
    "P&ID",
    "نقشه لوله‌کشی و ابزار دقیق",
    "",
    "Process basis, PFD"
  ],
  [
    "PID",
    "Utility Flow Diagram (UFD)",
    "نمودار جریان یوتیلیتی",
    "",
    "Utility balance, process basis"
  ],
  [
    "PID",
    "Process Flow Diagram (PFD)",
    "نمودار جریان فرآیند",
    "",
    "Process simulation, process basis"
  ],
  [
    "PID",
    "Auxiliary Flow Diagram (AFD)",
    "نمودار جریان جانبی",
    "",
    "Process basis, utility data"
  ],
  [
    "PID",
    "P&ID Legend & General Notes",
    "راهنما و یادداشت‌های عمومی P&ID",
    "",
    "Drafting standard, design criteria"
  ],
  [
    "HVAC",
    "HVAC Layout",
    "جانمایی تهویه مطبوع",
    "",
    "Building layout, design criteria"
  ],
  [
    "HVAC",
    "HVAC Duct Layout",
    "جانمایی کانال HVAC",
    "",
    "HVAC layout, airflow calculations"
  ],
  [
    "HVAC",
    "HVAC Equipment Schedule",
    "فهرست تجهیزات HVAC",
    "",
    "Load calculation, datasheets"
  ],
  [
    "HVAC",
    "HVAC Load Calculation",
    "محاسبات بار HVAC",
    "",
    "Building data, climatic criteria"
  ],
  [
    "CIV",
    "Plot Plan",
    "پلان جانمایی سایت",
    "",
    "Site survey, design basis"
  ],
  [
    "CIV",
    "Foundation Plan & Details",
    "پلان و جزئیات فونداسیون",
    "",
    "Geotechnical report, equipment loads"
  ],
  [
    "CIV",
    "Structural Layout",
    "جانمایی سازه",
    "",
    "Plot plan, structural criteria"
  ],
  [
    "CIV",
    "Architectural Layout",
    "نقشه معماری",
    "",
    "Building requirements, design criteria"
  ],
  [
    "CIV",
    "Road & Drainage Layout",
    "جانمایی راه و زهکشی",
    "",
    "Topographic survey, hydrology study"
  ],
  [
    "CIV",
    "Building Layout",
    "پلان ساختمان",
    "",
    "User requirements, architectural criteria"
  ],
  [
    "PROC",
    "Material Requisition (MR)",
    "درخواست خرید کالا",
    "",
    "Approved datasheets, specifications"
  ],
  [
    "PROC",
    "MTO",
    "مقادیر مصالح",
    "MTO",
    "Approved layouts, schedules"
  ],
  [
    "PROC",
    "Bulk Material List",
    "فهرست مصالح عمده",
    "",
    "MTO, material specifications"
  ],
  [
    "PROC",
    "Valve List",
    "فهرست شیرآلات",
    "Line/Equipment List",
    "P&ID, line list, datasheets"
  ],
  [
    "PROC",
    "Line List",
    "فهرست خطوط",
    "Line/Equipment List",
    "P&ID, process data"
  ],
  [
    "PROC",
    "Equipment List",
    "فهرست تجهیزات",
    "Line/Equipment List",
    "PFD, equipment datasheets"
  ],
  [
    "GEN",
    "Master Document List (MDL)",
    "فهرست مادر مدارک",
    "",
    "Contract deliverables, project scope"
  ],
  [
    "GEN",
    "Document Control Procedure",
    "روش اجرایی کنترل مدارک",
    "",
    "Project procedures, document numbering"
  ],
  [
    "GEN",
    "Project Quality Plan",
    "برنامه کیفیت پروژه",
    "",
    "Contract requirements, quality standards"
  ],
  [
    "GEN",
    "HSE Plan",
    "برنامه ایمنی و محیط زیست",
    "",
    "HSE requirements, risk register"
  ],
  [
    "GEN",
    "Project Schedule",
    "برنامه زمان‌بندی پروژه",
    "",
    "Scope, milestones, resource plan"
  ],
  [
    "GEN",
    "Site Survey Report",
    "گزارش برداشت سایت",
    "",
    "Survey scope, site data"
  ],
  [
    "GEN",
    "Design Criteria",
    "مبانی طراحی",
    "",
    "Contract, codes and standards"
  ],
  [
    "GEN",
    "Calculation Report",
    "گزارش محاسبات",
    "",
    "Design inputs, methodology"
  ]
]

def _catalogue_family(code, family_en, family_fa, discipline, preparable_class, typical_inputs):
    return {"code": code, "family_en": family_en, "family_fa": family_fa,
            "discipline": discipline, "preparable_class": preparable_class,
            "layer": TAXONOMY["PRECEDENCE"].get(preparable_class, "L1 Input / Manual")}

DOC_CATALOGUE = {
    "SECTIONS": TAXONOMY["SECTIONS"],
    "FAMILIES": [_catalogue_family(f"{section}-{i:03d}", name, fa, section, prep, inputs)
        for section in (s["code"] for s in TAXONOMY["SECTIONS"])
        for i, (sec, name, fa, prep, inputs) in enumerate((x for x in _DOC_FAMILY_SPECS if x[0] == section), 1)],
    "STATUSES": ["Not Started", "In Progress", "Issued For Review", "Issued For Design", "As-Built", "Cancelled"],
}


# Deliverable generation contracts. Family codes are resolved from the catalogue by exact
# family title so this table cannot introduce catalogue codes of its own.
_GENERATOR_FAMILIES = {
    "Instrument Index": "instrument_index",
    "IO List": "io_list",
    "Instrument Cable Schedule": "cable_schedule",
    "Cause & Effect": "cause_effect",
    "Alarm & Trip Set Point List": "alarm_trip",
    "Loop Sketch": "loop_sketch",
    "Instrument Hook-Up": "hookup",
    "F&G Cause & Effect": "fg_cause_effect",
    "F&G IO List": "fg_io_list",
    "F&G Cable Schedule": "fg_cable_schedule",
    "Telecom Cable Schedule": "telecom_cable_schedule",
    "Telecom Load List": "telecom_load_list",
    "Telecom Device List": "telecom_device_list",
    "Load List": "load_list",
    "Cable Schedule": "electrical_cable_schedule",
    "Motor List": "motor_list",
    "Line List": "line_list",
    "Equipment List": "equipment_list",
    "Valve List": "valve_list",
    "MTO": "mto",
}
_DOC_CODES_BY_TITLE = {item["family_en"]: item["code"] for item in DOC_CATALOGUE["FAMILIES"]}
GENERATION = {
    "DELIVERABLE_FAMILIES": {
        _DOC_CODES_BY_TITLE[title]: generator
        for title, generator in _GENERATOR_FAMILIES.items()
        if title in _DOC_CODES_BY_TITLE
    },
    "REQUIRED_INPUTS": {
        "instrument_index": ("tag", "type", "service"),
        "io_list": ("tag", "signal_kind"),
        "cable_schedule": ("tag", "signal_kind", "from_tag", "to_tag"),
        "cause_effect": ("cause_tag", "effect_tag"),
        "alarm_trip": ("tag", "alarm_type", "setpoint"),
        "loop_sketch": ("tag", "type"),
        "hookup": ("tag", "type", "service"),
        "fg_cause_effect": ("cause_tag", "effect_tag"),
        "fg_io_list": ("tag", "signal_kind"),
        "fg_cable_schedule": ("tag", "signal_kind", "from_tag", "to_tag"),
        "telecom_cable_schedule": ("tag", "signal_kind", "from_tag", "to_tag"),
        "telecom_load_list": ("tag", "load"),
        "telecom_device_list": ("tag", "type"),
        "load_list": ("tag", "load"),
        "electrical_cable_schedule": ("tag", "from_tag", "to_tag", "cable_type", "size"),
        "motor_list": ("tag", "power_kw", "voltage"),
        "line_list": ("tag", "service", "size", "from_equipment", "to_equipment"),
        "equipment_list": ("tag", "type", "service"),
        "valve_list": ("tag", "type", "size", "rating"),
        "mto": ("item", "quantity", "unit"),
    },
    "COLUMNS": {
        "instrument_index": ("tag", "type", "service", "unit", "subsystem", "source"),
        "io_list": ("tag", "signal_kind", "protocol", "subsystem", "channels", "source"),
        "cable_schedule": ("tag", "signal_kind", "cable_type", "cores", "shielding", "from_tag", "to_tag", "length_m", "size", "source"),
        "cause_effect": ("cause_tag", "cause_type", "effect_tag", "effect", "logic", "sil", "source"),
        "alarm_trip": ("tag", "alarm_type", "setpoint", "unit", "source"),
        "loop_sketch": ("tag", "type", "service", "signal_kind", "source"),
        "hookup": ("tag", "type", "service", "hookup_type", "mounting_type", "tapping_orientation", "source"),
        "fg_cause_effect": ("cause_tag", "cause_type", "effect_tag", "effect", "logic", "sil", "source"),
        "fg_io_list": ("tag", "signal_kind", "protocol", "subsystem", "channels", "source"),
        "fg_cable_schedule": ("tag", "signal_kind", "cable_type", "cores", "shielding", "from_tag", "to_tag", "length_m", "size", "source"),
        "telecom_cable_schedule": ("tag", "signal_kind", "cable_type", "from_tag", "to_tag", "length_m", "size", "source"),
        "telecom_load_list": ("tag", "load", "unit", "source"),
        "telecom_device_list": ("tag", "type", "description", "service", "source"),
        "load_list": ("tag", "load", "unit", "voltage", "source"),
        "electrical_cable_schedule": ("tag", "cable_type", "size", "from_tag", "to_tag", "length_m", "source"),
        "motor_list": ("tag", "power_kw", "voltage", "service", "source"),
        "line_list": ("tag", "service", "size", "rating", "material", "from_equipment", "to_equipment", "source"),
        "equipment_list": ("tag", "type", "description", "service", "source"),
        "valve_list": ("tag", "type", "size", "rating", "service", "source"),
        "mto": ("item", "quantity", "unit", "description", "source"),
    },
    "UNKNOWN_MARKER": "NEEDS REVIEW",
    "MAX_ROWS_PER_SHEET": 500,
}

# Engineering rule parameters are centralized here so rule behavior is auditable.
RULES = {
    "signal_inference": {
        "transmitters": ("PT", "TT", "FT", "LT", "AT"),
        "controllers": ("FIC", "LIC", "PIC", "TIC"),
        "switches": ("PSH", "PSL", "LSH", "LSL", "TSH"),
        "discrete_outputs": ("SOV", "XV", "BDV", "SDV"),
        "hand_switches": ("HS",),
        "transmitter_signal": "AI",
        "transmitter_protocol": "4-20mA HART",
        "controller_signals": ("AI", "AO"),
        "controller_protocol": "4-20mA HART",
        "switch_signal": "DI",
        "switch_protocol": "Dry Contact",
        "discrete_output_signal": "DO",
        "discrete_output_protocol": "24VDC",
        "hand_switch_signal": "DI",
        "hand_switch_protocol": "Dry Contact",
        "unknown_signal": "UNKNOWN",
        "mapped_confidence": 1.0,
        "unknown_confidence": 0.0,
        "safety_prefixes": ("ESD", "SIS"),
        "default_subsystem": "DCS",
        "safety_subsystem": "ESD/SIS",
    },
    "cable_calculator": {
        "reserve_percent": 20.0, "percent_base": 100.0,
        "core_counts": {"AI": 2, "AO": 2, "DI": 2, "DO": 2},
        "cable_types": {"AI": "Instrumentation twisted pair", "AO": "Instrumentation twisted pair", "DI": "Instrumentation multicore", "DO": "Instrumentation multicore"},
        "shielding": {"AI": "Individual and overall shield", "AO": "Individual and overall shield", "DI": "Overall shield", "DO": "Overall shield"},
        "safety_subsystems": ("ESD", "SIS", "ESD/SIS"), "unknown_signal_kind": "UNKNOWN",
        "size_bands": ({"max_length": 100.0, "size": "0.75 mm2"}, {"max_length": 500.0, "size": "1.0 mm2"}, {"max_length": 1000.0, "size": "1.5 mm2"}),
        "mapped_confidence": 1.0, "review_confidence": 0.5, "unknown_confidence": 0.0,
    },
    "hookup_selector": {
        "service_phase": {"gas": "gas", "steam": "steam", "liquid": "liquid", "slurry": "slurry", "viscous": "viscous"},
        "phase_orientation": {"gas": "top", "steam": "top", "liquid": "side", "slurry": "diaphragm seal", "viscous": "diaphragm seal"},
        "manifold_instrument_types": ("DPT", "DP", "PDT"), "three_valve_manifold": "3-valve", "five_valve_manifold": "5-valve",
        "five_valve_pressure_threshold": 40.0,
        "air_consumption": {"XV": 0.2, "SOV": 0.1, "BDV": 0.3, "SDV": 0.3},
        "mounting_types": {"PT": "pipe-mounted", "TT": "thermowell-mounted", "FT": "pipe-mounted", "LT": "vessel-mounted", "DPT": "manifold-mounted", "DP": "manifold-mounted", "PDT": "manifold-mounted", "XV": "line-mounted", "SOV": "panel-mounted", "BDV": "line-mounted", "SDV": "line-mounted"},
        "typical_refs": {"PT": "HK-PT-TYP", "TT": "HK-TT-TYP", "FT": "HK-FT-TYP", "LT": "HK-LT-TYP", "DPT": "HK-DPT-TYP", "DP": "HK-DP-TYP", "PDT": "HK-PDT-TYP", "XV": "HK-XV-TYP", "SOV": "HK-SOV-TYP", "BDV": "HK-BDV-TYP", "SDV": "HK-SDV-TYP"},
        "mapped_confidence": 1.0, "unknown_confidence": 0.0,
    },
    "cause_effect": {
        "cause_detection": {
            "cause_tags": ("PSH", "PSL", "LSH", "LSL", "TSH", "TSL", "FAL", "LAH", "LAL"),
            "safety_subsystems": ("ESD", "SIS", "ESD/SIS"),
            "source": "assumed"
        },
        "effect_mapping": {
            "equipment_types": {
                "PUMP": "stop pump",
                "VALVE": "close valve",
                "ESD_VALVE": "close valve",
                "VENT_VALVE": "open valve",
                "STARTER": "stop pump",
                "PUMP_START": "start",
                "START_COMMAND": "start",
                "ALARM": "alarm only"
            },
            "subsystems": {"ESD": "close valve", "SIS": "close valve", "ESD/SIS": "close valve"},
            "source": "assumed"
        },
        "sil_mapping": {
            "by_prefix": {"SIS-": 2, "ESD-": 2},
            "min": 1,
            "max": 3,
            "source": "assumed"
        },
        "logic_selection": {
            "single_cause_max": 1,
            "and_cause_max": 2,
            "single_logic": "OR",
            "and_logic": "AND",
            "voting_logic": "2oo3",
            "source": "assumed"
        },
        "mapped_confidence": 1.0,
        "unknown_confidence": 0.0
    }
}

def scaled(cfg: Config, value: float) -> float:
    """Scale a 300-DPI pixel value to the configured rendering DPI."""
    return value * cfg.dpi / 300.0


# Presentation-only workbook layout and styling. These values do not affect engineering rules.
RENDER = {
    "doc_sheets": {
        "LINE_LIST": ["Line List"],
        "EQUIP_LIST": ["Equipment List"],
        "INST_INDEX": ["Instrument Index"],
        "IO_LIST": ["IO List"],
        "CABLE_SCHED": ["Cable Schedule"],
        "HOOKUP": ["Hook-up"],
        "CE_MATRIX": ["Cause & Effect"],
        "ALARM_TRIP": ["Alarm & Trip"],
        "HOOKUP": ["Hook-up"],
        "LOOP_DWG": ["Instrument Index", "IO List", "Cable Schedule"],
    },
    "doc_drawings": {"HOOKUP": "hookup", "LOOP_DWG": "loop"},
    "cad": {"px_per_mm": DEFAULT.px_per_mm, "insunits": 4,
        "text_height_mm": 2.5, "note_height_mm": 2.0,
        "grid_columns": 2, "grid_column_spacing_mm": 180.0,
        "grid_row_spacing_mm": 100.0, "row_pitch_mm": 100.0, "col_pitch_mm": 180.0,
        "placeholder_missing_text": "NEEDS REVIEW", "grid_origin_x_mm": 0.0,
        "grid_origin_y_mm": 0.0, "title_block_origin_x_mm": 0.0,
        "title_block_origin_y_mm": 0.0, "note_line_spacing_mm": 5.0,
        "geometry_layers": {"line": "PIPING_PROCESS", "circle": "INSTRUMENT_BUBBLES", "rectangle": "EQUIPMENT", "text": "ANNOTATIONS"}},
    "sheet_names": (
        "Cover", "Instrument Index", "IO List", "Cause & Effect",
        "Cable Schedule", "Hook-up", "Alarm & Trip", "Line List",
        "Equipment List", "Document Graph", "Decisions", "Revision Log", "Guide",
    ),
    "document_register": {
        "columns": ("Section", "Code", "Rows", "Families", "Preparable", "Manual"),
        "family_columns": ("Family", "Count", "Preparable Class", "Precedence Layer"),
        "widths": (28, 12, 12, 14, 14, 12),
        "family_widths": (48, 12, 24, 24),
        "no_register_note": "No document register uploaded for this project.",
        "section_names": {section["code"]: section["name_en"] for section in TAXONOMY["SECTIONS"]},
    },
    "columns": {
        "Cover": ("Field", "Value"),
        "Instrument Index": ("tag", "instrument_type", "variable", "service", "subsystem"),
        "IO List": ("tag", "kind", "protocol", "subsystem", "channels"),
        "Cause & Effect": ("cause_tag", "cause_type", "effect", "logic", "sil", "needs_review"),
        "Cable Schedule": ("tag", "cable_type", "cores", "pairs", "shielding", "from_location", "to_location", "length_m", "size", "segregation_group"),
        "Hook-up": ("tag", "hookup_type", "tapping_orientation", "manifold", "air_required", "air_consumption", "mounting_type", "typical_ref"),
        "Alarm & Trip": ("cause_tag", "cause_type", "effect", "logic", "sil", "needs_review"),
        "Line List": ("tag", "line_number", "service", "size", "rating", "material", "from_equipment", "to_equipment"),
        "Equipment List": ("tag", "equipment_type", "description", "service", "subsystem"),
        "Document Graph": ("record_type", "id", "code", "title", "discipline", "phase", "format", "owner", "status", "from", "to", "rel"),
        "Decisions": ("rule_id", "scope", "input", "output", "evidence", "confidence"),
        "Revision Log": ("revision_id", "revision", "status", "created_at", "author", "summary"),
        "Guide": ("Topic", "Note"),
    },
    "column_widths": {
        "Cover": (22, 42),
        "Instrument Index": (20, 18, 22, 24, 16),
        "IO List": (20, 14, 22, 16, 20),
        "Cause & Effect": (20, 16, 22, 14, 10, 16),
        "Cable Schedule": (20, 30, 10, 10, 28, 22, 22, 14, 16, 18),
        "Hook-up": (20, 20, 22, 16, 16, 18, 22, 20),
        "Alarm & Trip": (20, 16, 22, 14, 10, 16),
        "Line List": (18, 20, 22, 12, 14, 18, 22, 22),
        "Equipment List": (20, 20, 30, 22, 16),
        "Document Graph": (16, 18, 16, 30, 18, 14, 12, 18, 16, 18, 18, 16),
        "Decisions": (16, 24, 36, 36, 48, 14),
        "Revision Log": (18, 14, 16, 24, 22, 36),
        "Guide": (24, 100),
    },
    "header_fill": "1F4E78",
    "header_font_color": "FFFFFF",
    "header_font_bold": True,
    "header_row": 1,
    "freeze_panes": "A2",
    "autofilter": True,
    "missing_value": "NEEDS REVIEW",
    "guide_note": 'RULES values marked source="assumed" are provisional until confirmed by the Design Basis.',
    "guide_rows": (
        ("Purpose", "Presentation-only workbook export. No engineering calculations are performed."),
        ("Data quality", "Missing or blank model values are displayed as NEEDS REVIEW."),
        ("Assumed RULES tables", "cause_effect.cause_detection, cause_effect.effect_mapping, cause_effect.sil_mapping, and cause_effect.logic_selection each have source=assumed."),
        ("Execution status", 'All values from those four assumed tables are provisional. Workbook outputs are NOT an execution basis until the Design Basis confirms them.'),
        ("Engineering rules", 'RULES values marked source="assumed" are provisional until confirmed by the Design Basis.'),
        ("Review", "Verify all generated schedules against approved project documents before engineering use."),
    ),
}


def rule_set_version() -> str:
    """Return an 8-character fingerprint of the canonical engineering RULES JSON."""
    canonical = json.dumps(RULES, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:8]


def _fingerprint_value(value):
    """Convert DXF attribute values to stable JSON-compatible primitives."""
    if isinstance(value, bytes):
        return {"bytes": value.hex()}
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(key): _fingerprint_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_fingerprint_value(item) for item in value]
    if hasattr(value, "x") and hasattr(value, "y"):
        return [_fingerprint_value(component) for component in value]
    if hasattr(value, "__iter__"):
        try:
            return [_fingerprint_value(item) for item in value]
        except TypeError:
            pass
    return str(value)


_VOLATILE_DXF_HEADER_VARS = {
    "$TDCREATE", "$TDUPDATE", "$TDINDWG", "$TDUSRTIMER",
    "$FINGERPRINTGUID", "$VERSIONGUID",
}


def template_fingerprint(path: str) -> str:
    """Return an 8-character SHA-256 fingerprint of DXF content, not file bytes.

    Volatile time/GUID header metadata and DXF handles/ownership bookkeeping are
    excluded, so identical drawing content fingerprints identically regardless
    of file timestamps or serialization metadata.
    """
    import ezdxf

    doc = ezdxf.readfile(path)
    header = {
        key: _fingerprint_value(doc.header.get(key))
        for key in doc.header.varnames()
        if key.upper() not in _VOLATILE_DXF_HEADER_VARS
    }
    layers = sorted(
        (
            {
                "name": layer.dxf.name,
                "attributes": _fingerprint_value({
                    key: value
                    for key, value in layer.dxf.all_existing_dxf_attribs().items()
                    if key not in {"handle", "owner", "extension_dict", "reactors"}
                }),
            }
            for layer in doc.layers
        ),
        key=lambda item: item["name"].casefold(),
    )
    ignored_entity_keys = {
        "handle", "owner", "paperspace", "reactors", "extension_dict",
    }
    entities = []
    for block in doc.blocks:
        for entity in block:
            attributes = {
                key: _fingerprint_value(value)
                for key, value in entity.dxf.all_existing_dxf_attribs().items()
                if key not in ignored_entity_keys
            }
            entities.append({
                "layout": block.name,
                "type": entity.dxftype(),
                "layer": entity.dxf.get("layer", "0"),
                "attributes": attributes,
            })
    entities.sort(
        key=lambda item: json.dumps(item, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    )
    canonical = {
        "header": header,
        "layers": layers,
        "entities": entities,
    }
    encoded = json.dumps(
        canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:8]


# Values that must never be used as an API signing secret in a deployed environment.
INSECURE_PID_SECRET_KEY_VALUES = frozenset({
    "change-me",
    "changeme",
    "default",
    "dev-secret",
    "development-secret",
    "replace-me",
    "replace-with-a-random-secret",
    "secret",
    "your-secret-key",
})


# Measurement-only tiled raster text harvesting. All OCR/grid limits are additive.
RASTER_TEXT = {
    "TILE_GRID_ROWS": 3,
    "TILE_GRID_COLUMNS": 2,
    "DPI": 300,
    "POINTS_PER_INCH": 72.0,
    "PSM": 11,
    "MIN_CONFIDENCE": 35.0,
    "MAX_TILES": 6,
    "MAX_IMAGE_PIXELS": 80000000,
    "TESSERACT_COMMAND": "tesseract",
    "TAG_PATTERN": r"\b(?:[A-Z]{1,5}\s*[- ]?\s*\d{6}[A-Z]?|LSHH|TT|FT|PG)\b",
    "LINE_NUMBER_PATTERN": r"\b\d{2}-\d{2}[A-Z]-\d(?:\s+\d/\d)?\s*\"?-?[A-Z]{0,3}(?=$|[\s,;])",
    "SIZE_PATTERN": r"(?<![A-Z0-9])\d+(?:/\d+)?\s*\"",
    "SETPOINT_PATTERN": r"\b\d+(?:\.\d+)?\s*(?:bar|PSIG)\b",
    "EQUIPMENT_PATTERN": r"\b(?:C|V|F)-\d{3}\b",
    "LINK_PATTERN": r"\b(?:FROM|TO)\s+[^\n;]+|\bLOCATE\s+NEAR\s+[^\n;]+",
}


# P&ID-only extraction and scoring policy. The instrument list is an external oracle.
P2ID = {
    # Mirror the established Phase 21 vector geometry values; no threshold tuning.
    "bubble_min_pt": 29.0,
    "bubble_max_pt": 37.0,
    "bubble_square_delta_pt": 2.0,
    "merge_tolerance_pt": 2.0,
    "glyph_height_min_pt": 5.5,
    "glyph_height_max_pt": 9.5,
    "glyph_width_min_pt": 0.2,
    "glyph_width_max_pt": 7.5,
    "row_y_tolerance_pt": 2.5,
    "feature_tolerance": 0.12,
    "feature_bar_min": 0.25,
    "min_glyph_rows": 2,
    "review_confidence_below": 1.0,
    "empty_confidence": 0.0,
    "instrument_index_family_code": "INS-002",
    "io_list_family_code": "INS-003",
    # Oracle parsing is confined to scripts/score_pid_only.py.
    "pid_document_id_pattern": r"\bPID-(?P<drawing>\d{4})\b",
    "pid_page_suffix_pattern": r"(?:\bPAGE\s*(?P<page>\d{1,2})|[/#-]P(?P<page_suffix>\d{1,2}))$",
    "page_number_base": 1,
    "instrument_tag_headers": (
        "instrument tag", "instrument tag no", "tag", "tag no",
        "tag number", "instrument tag number",
    ),
    "pid_number_headers": ("p&id no", "pid no", "p&id number", "pid number"),
}
