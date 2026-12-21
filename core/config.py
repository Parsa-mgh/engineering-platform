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
        "Cover", "Document Register", "Instrument Index", "IO List", "Cause & Effect",
        "Cable Schedule", "Hook-up", "Alarm & Trip", "Line List",
        "Equipment List", "Document Graph", "Decisions", "Revision Log", "Guide",
    ),
    "document_register": {
        "columns": ("Section", "Code", "Rows", "Families", "Preparable", "Manual"),
        "family_columns": ("Family", "Count", "Preparable Class", "Precedence Layer"),
        "widths": (28, 12, 12, 14, 14, 12),
        "family_widths": (48, 12, 24, 24),
        "no_register_note": "No document register uploaded for this project.",
    },
    "columns": {
        "Cover": ("Field", "Value"),
        "Document Register": ("Section", "Code", "Rows", "Families", "Preparable", "Manual"),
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
        "Document Register": (28, 12, 12, 14, 14, 12),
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
