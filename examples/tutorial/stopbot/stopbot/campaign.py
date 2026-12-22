"""The simulation campaign: every scenario, several seeds, one JSON result.

    python -m stopbot.campaign --out results/

writes results/campaign.json shaped as {row: {metric: value}}, one row per scenario,
which is the shape Groundcase acceptance criteria read.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .sim import Scenario, run

SCENARIOS = {
    f"{floor}-{speed}": Scenario(speed=speed, floor=floor)
    for floor in ("dry", "wet") for speed in (0.5, 1.0, 1.5)
}
SCENARIOS.update({
    "dropout-dry": Scenario(floor="dry", dropout_at=1.5),
    "dropout-wet": Scenario(floor="wet", dropout_at=1.5),
    "popup-dry": Scenario(floor="dry", popup_at=0.8),
    "popup-wet": Scenario(floor="wet", popup_at=0.8),
})


def evaluate(seeds: int = 20) -> dict:
    out = {}
    for name, sc in SCENARIOS.items():
        rs = [run(sc, seed) for seed in range(seeds)]
        out[name] = {
            "runs": len(rs),
            "margin_min": min(r.margin for r in rs),
            "collisions": sum(r.collided for r in rs) / len(rs),
            "impact_speed_max": max(r.impact_speed for r in rs),
            "decel_cmd_max": max(r.max_decel_cmd for r in rs),
        }
    return out


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("results"))
    p.add_argument("--seeds", type=int, default=20)
    a = p.parse_args(argv)
    res = evaluate(a.seeds)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "campaign.json").write_text(json.dumps(res, indent=2))
    for name, r in res.items():
        print(f"{name:12} margin_min {r['margin_min']:+.3f} m  collisions {r['collisions']:.0%}  "
              f"impact {r['impact_speed_max']:.2f} m/s")


if __name__ == "__main__":
    main()
