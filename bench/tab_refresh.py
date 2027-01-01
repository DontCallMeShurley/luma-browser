"""Replay the same compact loading, title and completion events in both browser shells."""
from pathlib import Path

from tab_updates import EXCLUDES, FIXTURE, SCENARIOS, run

BASELINE = "bda0a2869e39c3cd32d1091f7f6653f2fec94472"
METHOD = (
    "Both versions receive the same 18 compact tab updates for six simulated navigations. "
    "Each batch includes JSON decoding, synchronous shell dispatch, control readback and forced "
    "layout at every step. Alternate order and exclude one warm-up per browser and tab count."
)

if __name__ == "__main__":
    cases = {name: dict(case, compact=True) for name, case in SCENARIOS.items()}
    run(FIXTURE, cases, METHOD, EXCLUDES, BASELINE, 18, Path(__file__).with_name("tab_updates.py"), __doc__)
