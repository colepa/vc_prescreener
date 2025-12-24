import os
from typing import Dict, Tuple

from openpyxl import load_workbook

from models import Subscores  # your existing subscores model


ALLOWED_FACTORS = [
    "thesis_fit",
    "team",
    "market",
    "traction",
    "product_usp",
    "competition_dynamics",
    "go_to_market",
]

DEFAULT_WEIGHTS = {
    "thesis_fit": 20,
    "team": 30,
    "market": 20,
    "traction": 10,
    "product_usp": 10,
    "competition_dynamics": 5,
    "go_to_market": 5,
}

_SCORECARD_WEIGHTS: Dict[str, float] = {}
_THESIS_TEXT: str = ""


def _normalize_weights(raw_weights: Dict[str, float]) -> Dict[str, float]:
    total = sum(raw_weights.values())
    if total <= 0:
        raise ValueError("Total weight must be > 0")
    return {factor: w / total for factor, w in raw_weights.items()}


def _load_weights_sheet(ws) -> Dict[str, float]:
    factor_col = None
    weight_col = None

    # header row
    for cell in ws[1]:
        header = (cell.value or "").strip().lower()
        if header == "factor":
            factor_col = cell.column
        elif header == "weight":
            weight_col = cell.column

    if factor_col is None or weight_col is None:
        raise ValueError("Scorecard must have 'factor' and 'weight' columns in the header row.")

    raw_weights: Dict[str, float] = {}

    for row in ws.iter_rows(min_row=2):
        factor_cell = row[factor_col - 1]
        weight_cell = row[weight_col - 1]

        factor = (factor_cell.value or "").strip()
        if not factor:
            continue

        if factor not in ALLOWED_FACTORS:
            raise ValueError(f"Unknown factor '{factor}' in scorecard. Allowed: {ALLOWED_FACTORS}")

        try:
            weight_val = float(weight_cell.value)
        except (TypeError, ValueError):
            raise ValueError(f"Invalid weight for factor '{factor}'. Must be numeric.")

        if weight_val < 0:
            raise ValueError(f"Weight for factor '{factor}' must be non-negative.")

        raw_weights[factor] = weight_val

    if not raw_weights:
        raise ValueError("No valid factor rows found in scorecard.")

    return _normalize_weights(raw_weights)


def _load_thesis_sheet(wb) -> str:
    """
    Look for a sheet named 'thesis' or 'firm_thesis'.
    Concatenate all non-empty cell values into a multi-line thesis string.
    """
    thesis_sheet = None
    for name in wb.sheetnames:
        if name.lower() in ("thesis", "firm_thesis"):
            thesis_sheet = wb[name]
            break

    if thesis_sheet is None:
        # optional fallback if you want something instead of empty:
        return os.getenv("DEFAULT_THESIS", "")

    lines = []
    for row in thesis_sheet.iter_rows(values_only=True):
        for value in row:
            if value:
                lines.append(str(value).strip())

    return "\n".join(lines).strip()


def load_scorecard_from_excel(path: str) -> Tuple[Dict[str, float], str]:
    """
    Load factor weights AND thesis text from an Excel file.

    Returns: (weights_dict_normalized, thesis_text)
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"Scorecard file not found: {path}")

    wb = load_workbook(path, data_only=True)

    # Weights: use the active sheet (or you could look for a 'weights' sheet by name)
    ws_weights = wb.active
    weights = _load_weights_sheet(ws_weights)

    thesis_text = _load_thesis_sheet(wb)

    return weights, thesis_text


def _load_initial_scorecard():
    global _SCORECARD_WEIGHTS, _THESIS_TEXT

    path = os.getenv("SCORECARD_PATH", "scorecard.xlsx")
    if os.path.exists(path):
        try:
            weights, thesis = load_scorecard_from_excel(path)
            _SCORECARD_WEIGHTS = weights
            _THESIS_TEXT = thesis
            print(f"[scorecard] Loaded weights from {path}: {_SCORECARD_WEIGHTS}")
            print(f"[scorecard] Loaded thesis: {(_THESIS_TEXT[:80] + '...') if len(_THESIS_TEXT) > 80 else _THESIS_TEXT}")
            return
        except Exception as e:
            print(f"[scorecard] Failed to load {path}, falling back to defaults: {e}")

    _SCORECARD_WEIGHTS = _normalize_weights(DEFAULT_WEIGHTS)
    _THESIS_TEXT = os.getenv("DEFAULT_THESIS", "")
    print(f"[scorecard] Using default weights: {_SCORECARD_WEIGHTS}")
    if _THESIS_TEXT:
        print(f"[scorecard] Using default thesis from env.")


def get_weights() -> Dict[str, float]:
    return dict(_SCORECARD_WEIGHTS)


def set_weights(new_weights: Dict[str, float]):
    global _SCORECARD_WEIGHTS
    _SCORECARD_WEIGHTS = dict(new_weights)


def get_thesis() -> str:
    return _THESIS_TEXT


def set_thesis(thesis: str):
    global _THESIS_TEXT
    _THESIS_TEXT = thesis or ""


def compute_overall_from_subscores(subscores: Subscores) -> int:
    weights = _SCORECARD_WEIGHTS
    total = 0.0

    for factor, weight in weights.items():
        value = getattr(subscores, factor)
        total += weight * float(value)

    score_0_100 = round(total * 10)
    return int(score_0_100)


# Initialize on import
_load_initial_scorecard()
