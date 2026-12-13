# "A Matter of Time": escape-room simulation (Simulation 0571-3110, Part A, Group 18)

This is a discrete-event simulation of one operating week of the escape-room complex, under two task-allocation policies: base and alternative.
The bonus part is a live dashboard that animates the simulation.

## Contents

| Path | What it is |
|---|---|
| `Simulation_Group18.py` | The simulation model, metrics, figures and comparison table. |
| `Dashboard_Group18.py` | The dashboard (Streamlit). It reads the model through a read-only hook and never writes files. |
| `requirements.txt` | Package versions; Python 3.12. |
| `results/` | The official outputs: 3 CSV files, 15 figures and 4 one-day event traces. |
| `docs/model_decisions.md` | Implementation decisions A1–A12, cited in the code. |
| `docs/logo.png`, `static/fonts/`, `.streamlit/config.toml` | Logo, bundled Rubik font (with its licence) and theme, used by the dashboard. |

## Install

```
pip install -r requirements.txt
```

## Run the simulation

Run these commands from this folder:

```
python Simulation_Group18.py                          # 50 weeks x 2 policies -> results/
python Simulation_Group18.py --trace-day 1            # event trace of Sunday, week 0
python Simulation_Group18.py --trace-day 5 --week 7   # event trace of Thursday, week 7
```

- The full experiment takes under a minute and writes the CSV files and figures to `results/`.
- The trace commands write `trace_day<D>_base.txt` and `trace_day<D>_alt.txt`.
- With the default seed (20261), these three commands reproduce `results/` byte for byte.
- Options:
  - `--out <folder>` writes to another folder;
  - `--weeks N` sets the number of weeks;
  - `--seed S` sets the master seed;
  - `--check-weeks N` runs N full weeks with all invariant checks.
- `--week` is the 0-based week index.

## Run the dashboard

```
streamlit run Dashboard_Group18.py
```

The dashboard opens in the browser and has four tabs:

1. **Live floor:** one day of one policy, animated.
2. **Policy race:** the same day under both policies, side by side.
3. **Operator Gantt:** the operators' tasks over the day.
4. **Results:** a read-only view of `results/`.

Notes:
- Weeks are shown as 1–50; week k + 1 on screen is week index k in the model, with the same seeds.
- Start Streamlit from this folder, so the theme and the bundled font are found.
- The dashboard works offline.
