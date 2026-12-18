"""Central, immutable configuration for Scan2CAD thresholds."""
from __future__ import annotations

from dataclasses import dataclass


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
    }
}


def scaled(cfg: Config, value: float) -> float:
    """Scale a 300-DPI pixel value to the configured rendering DPI."""
    return value * cfg.dpi / 300.0
