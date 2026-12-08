"""Data loading for the Streamlit dashboard.

Reads the outputs of the ETL notebooks (data/freq_data/*.csv, data/shapes.geojson,
data/route_shape_ids.csv) and turns them into tables the map page can use.
Paths are resolved from this file, so the app runs from any working directory.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
FREQ_DIR = DATA_DIR / "freq_data"

DAY_TYPES = {"Weekday": "weekday", "Saturday": "saturday", "Sunday": "sunday"}

# Label -> (start_hr, end_hr), matching the file names freq_<day>_<start>_<end>.csv
TIME_WINDOWS = {
    "AM peak (6-9 AM)": (6, 9),
    "Midday (9 AM-3 PM)": (9, 15),
    "PM peak (3-7 PM)": (15, 19),
    "Evening (7 PM-midnight)": (19, 24),
    "Night (8 PM-6 AM)": (20, 30),
    "All day": (0, 30),
}

# Frequency tiers, best first. Upper bound in minutes (inclusive).
# Blues are one ordinal ramp (validated light->dark); gray marks "infrequent".
TIERS = [
    ("10 min or better", 10, "#0e3d7e", 5),
    ("10-15 min", 15, "#1b64be", 4),
    ("15-30 min", 30, "#338ced", 3),
    ("30-60 min", 60, "#84b9f3", 2.5),
    ("Over 60 min", float("inf"), "#9a9a9a", 1.5),
]
SINGLE_TRIP = ("One trip each way", None, "#9a9a9a", 1.5)
TIER_ORDER = [t[0] for t in TIERS] + [SINGLE_TRIP[0]]


def tier_for(minutes: float) -> tuple:
    if pd.isna(minutes):
        return SINGLE_TRIP
    for tier in TIERS:
        if minutes <= tier[1]:
            return tier
    return TIERS[-1]


def _fmt_clock(td: pd.Timedelta) -> str:
    """GTFS times run past 24:00, so 1 day 00:36 prints as 12:36 AM (+1)."""
    if pd.isna(td):
        return ""
    total_min = int(td.total_seconds() // 60)
    days, rem = divmod(total_min, 24 * 60)
    h, m = divmod(rem, 60)
    suffix = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12}:{m:02d} {suffix}" + (" (+1)" if days else "")


def load_frequencies(day_type: str, start_hr: int, end_hr: int) -> pd.DataFrame:
    """One row per route for a day type and time window, gaps in minutes."""
    path = FREQ_DIR / f"freq_{day_type}_{start_hr}_{end_hr}.csv"
    df = pd.read_csv(path, dtype={"route_short_name": str})
    for col in ("mean_gap", "median_gap", "first", "last"):
        df[col] = pd.to_timedelta(df[col])
    df["median_min"] = df["median_gap"].dt.total_seconds() / 60
    df["mean_min"] = df["mean_gap"].dt.total_seconds() / 60
    df["first_dep"] = df["first"].map(_fmt_clock)
    df["last_dep"] = df["last"].map(_fmt_clock)
    return df


def load_route_shapes() -> dict[str, list[list[list[float]]]]:
    """route_short_name -> list of line coordinate lists ([lon, lat] pairs).

    Coordinates are rounded to 5 decimals (about 1 m) and consecutive duplicates
    dropped, which keeps the page light without visibly changing the lines.
    """
    with open(DATA_DIR / "shapes.geojson") as f:
        features = json.load(f)["features"]
    by_shape = {}
    for feat in features:
        coords, out = feat["geometry"]["coordinates"], []
        for lon, lat in coords:
            pt = [round(lon, 5), round(lat, 5)]
            if not out or out[-1] != pt:
                out.append(pt)
        by_shape[str(feat["properties"]["shape_id"])] = out

    routes = pd.read_csv(DATA_DIR / "route_shape_ids.csv", dtype=str)
    shapes: dict[str, list] = {}
    for name, ids in zip(routes["route_short_name"], routes["shape_id"]):
        lines = [by_shape[s] for s in ids.strip("[]").split() if s in by_shape]
        if lines:
            shapes.setdefault(name, []).extend(lines)
    return shapes
