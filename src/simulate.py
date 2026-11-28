"""Simulate hourly load (kW) for three Alexandria distribution feeders.

The load is built from real Alexandria weather plus engineering assumptions:

    load_kw = peak_kw * base_profile * temp_factor * day_factor * noise

and a few random outage hours (load = 0).

Run from anywhere:
    python src/simulate.py
Output:
    data/load.csv  ->  time, temp, humidity, feeder, load_kw
"""

from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Paths (work no matter which folder you run the script from)
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
WEATHER_PATH = ROOT / "data" / "weather_alex.csv"
OUTPUT_PATH = ROOT / "data" / "load.csv"

# ---------------------------------------------------------------------------
# Calendar: Egyptian special periods (approximate dates)
# ---------------------------------------------------------------------------
RAMADAN_DATES = [
    ("2022-04-02", "2022-05-01"),
    ("2023-03-23", "2023-04-20"),
    ("2024-03-11", "2024-04-09"),
    ("2025-03-01", "2025-03-29"),
]
EID_DATES = [
    ("2022-05-02", "2022-05-04"), ("2022-07-09", "2022-07-12"),
    ("2023-04-21", "2023-04-23"), ("2023-06-28", "2023-07-01"),
    ("2024-04-10", "2024-04-12"), ("2024-06-16", "2024-06-19"),
    ("2025-03-30", "2025-04-01"), ("2025-06-06", "2025-06-09"),
]
FRIDAY = 4  # pandas day_of_week: Monday=0 ... Sunday=6

# ---------------------------------------------------------------------------
# Feeder settings (engineering assumptions, see NOTES.md)
# ---------------------------------------------------------------------------
FEEDERS = ["residential", "commercial", "industrial"]

# Normal-weather daily peak (kW)
PEAK_KW = {"residential": 600, "commercial": 450, "industrial": 1100}

# Hourly shape as a share of the daily peak, index = hour 0..23
PROFILES = {
    "residential": [0.50, 0.45, 0.42, 0.40, 0.40, 0.42, 0.50, 0.58, 0.60, 0.60, 0.62, 0.64,
                    0.66, 0.68, 0.68, 0.68, 0.70, 0.75, 0.82, 0.90, 0.96, 1.00, 0.85, 0.65],
    "commercial":  [0.25, 0.25, 0.25, 0.25, 0.25, 0.28, 0.35, 0.50, 0.70, 0.85, 0.95, 1.00,
                    1.00, 0.98, 0.95, 0.92, 0.90, 0.88, 0.85, 0.80, 0.70, 0.55, 0.40, 0.30],
    "industrial":  [0.45, 0.45, 0.45, 0.45, 0.45, 0.45, 0.50, 0.70, 1.00, 1.00, 1.00, 1.00,
                    1.00, 1.00, 1.00, 1.00, 0.95, 0.95, 0.95, 0.95, 0.95, 0.95, 0.95, 0.70],
}

# Temperature: extra load per °C above TEMP_BASE (air conditioning)
TEMP_BASE = 22
TEMP_K = {"residential": 0.05, "commercial": 0.035, "industrial": 0.008}

# Day multipliers
FRIDAY_FACTOR = {"residential": 1.00, "commercial": 0.60, "industrial": 0.30}
EID_FACTOR = {"residential": 0.88, "commercial": 0.50, "industrial": 0.20}

# Randomness
NOISE_STD = 0.05             # ±5% random variation
OUTAGE_HOURS_PER_YEAR = 10   # hours with load = 0


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------
def load_weather(path: Path = WEATHER_PATH) -> pd.DataFrame:
    """Read the Open-Meteo CSV and return columns: time, temp, humidity."""
    df = pd.read_csv(path, skiprows=3)
    df.columns = ["time", "temp", "humidity"]
    df["time"] = pd.to_datetime(df["time"])
    return df


# ---------------------------------------------------------------------------
# Calendar features
# ---------------------------------------------------------------------------
def in_periods(dates: pd.Series, periods: list[tuple[str, str]]) -> pd.Series:
    """Return 1 where the date falls inside any (start, end) period, else 0."""
    mask = pd.Series(False, index=dates.index)
    for start, end in periods:
        mask |= dates.between(pd.Timestamp(start), pd.Timestamp(end))
    return mask.astype(int)


def add_calendar(df: pd.DataFrame) -> pd.DataFrame:
    """Add columns: hour, weekday, month, is_friday, is_ramadan, is_eid."""
    df = df.copy()
    t = df["time"]
    df["hour"] = t.dt.hour
    df["weekday"] = t.dt.day_of_week
    df["month"] = t.dt.month
    df["is_friday"] = (df["weekday"] == FRIDAY).astype(int)

    day = t.dt.normalize()  # midnight, so every hour of the last day matches
    df["is_ramadan"] = in_periods(day, RAMADAN_DATES)
    df["is_eid"] = in_periods(day, EID_DATES)
    return df


# ---------------------------------------------------------------------------
# Load components (each returns a multiplier per hour)
# ---------------------------------------------------------------------------
def base_profile(hours: pd.Series, feeder: str) -> pd.Series:
    """Normal daily shape (0-1) for each hour."""
    return hours.map(lambda h: PROFILES[feeder][h])


def temp_factor(temp: pd.Series, feeder: str) -> pd.Series:
    """1.0 at or below TEMP_BASE °C; rises linearly when hotter."""
    degrees_above = (temp - TEMP_BASE).clip(lower=0)
    return 1 + TEMP_K[feeder] * degrees_above


def day_factor(df: pd.DataFrame, feeder: str) -> pd.Series:
    """Multiplier for Friday, Ramadan and Eid. Needs add_calendar() columns."""
    f = pd.Series(1.0, index=df.index)  # normal day
    h = df["hour"]

    # Friday
    f[df["is_friday"] == 1] *= FRIDAY_FACTOR[feeder]

    # Ramadan: load moves from daytime / iftar to late night
    ram = df["is_ramadan"] == 1
    if feeder == "residential":
        f[ram & h.between(17, 19)] *= 0.85            # iftar dip
        f[ram & ((h >= 21) | (h <= 1))] *= 1.15       # late-night peak
    elif feeder == "commercial":
        f[ram & h.between(9, 15)] *= 0.85             # quieter day
        f[ram & h.between(20, 23)] *= 1.25            # shops open late
    else:  # industrial
        f[ram] *= 0.95                                # shorter shifts

    # Eid replaces everything above
    f[df["is_eid"] == 1] = EID_FACTOR[feeder]
    return f


# ---------------------------------------------------------------------------
# Simulation
# ---------------------------------------------------------------------------
def simulate(weather: pd.DataFrame, feeder: str, seed: int = 42) -> pd.DataFrame:
    """Simulate hourly load (kW) for one feeder."""
    rng = np.random.default_rng(seed)
    df = add_calendar(weather)

    load = (
        PEAK_KW[feeder]
        * base_profile(df["hour"], feeder)
        * temp_factor(df["temp"], feeder)
        * day_factor(df, feeder)
        * rng.normal(1, NOISE_STD, len(df))
    )

    # Random outages
    n_outages = int(len(df) / 8760 * OUTAGE_HOURS_PER_YEAR)
    outage_idx = rng.choice(len(df), n_outages, replace=False)
    load.iloc[outage_idx] = 0

    out = df[["time", "temp", "humidity"]].copy()
    out["feeder"] = feeder
    out["load_kw"] = load.round(1)
    return out


def simulate_all(weather: pd.DataFrame) -> pd.DataFrame:
    """Simulate every feeder (different seed each) and stack them."""
    parts = [simulate(weather, feeder, seed=i) for i, feeder in enumerate(FEEDERS)]
    return pd.concat(parts, ignore_index=True)


def main() -> None:
    weather = load_weather()
    data = simulate_all(weather)
    data.to_csv(OUTPUT_PATH, index=False)
    print(f"Saved {len(data):,} rows to {OUTPUT_PATH}")
    print(data.groupby("feeder")["load_kw"].describe().round(1))


if __name__ == "__main__":
    main()
