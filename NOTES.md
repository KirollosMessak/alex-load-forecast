# Alexandria Load Forecast — Notes

## Goal

Forecast next-24h hourly load per feeder and warn before transformer overload.

## Feeders

### F1 — Residential (Smouha)

- Transformer rating: 1000 kVA
- Summer: peak ~850 kW at 21:00, night min ~400 kW at 05:00
- Winter: peak ~550 kW at 20:00, min ~250 kW
- Temperature effect: load rises above 22°C (AC)
- Friday: similar to weekdays, morning starts later
- Ramadan: dip at iftar (~18:00), peak moves to 22:00–01:00
- Eid: load ~10–15% lower (people travel)

### F2 — Commercial (Downtown)

- Transformer rating: 800 kVA
- Peak ~600 kW at 13:00, min ~150 kW at night
- Friday: ~40% lower until afternoon
- Ramadan: shops open late, peak at 21:00–23:00
- Eid: mostly closed, ~50% lower

### F3 — Industrial (Amreya)

- Transformer rating: 1500 kVA
- Flat ~1100 kW during shifts (08:00–16:00, 16:00–24:00)
- Night: ~500 kW
- Friday: ~30% of normal
- Eid: near shutdown (~20%)

## Simulator settings (calibrated, see src/simulate.py)
- Normal-weather peak: residential 600 kW, commercial 450 kW, industrial 1100 kW
- Temperature: +5% / +3.5% / +0.8% load per °C above 22°C
- Calibration: first try (3%/°C above 25°C) gave only +9% in August; raised to match the ~55% summer/winter gap

## Other effects

- Power factor: ~0.85 residential, ~0.9 industrial
- Outages: a few random hours per year with zero load
- Noise: about ±5% random variation

## Metric

- MAE in kW (easy to explain to engineers)
- Peak error: error on each day's highest hour (matters for overload)

## Data

- Weather: Open-Meteo hourly, Alexandria (31.20, 29.92), 2022–2025
- Load: simulated from these notes (no real company data)

