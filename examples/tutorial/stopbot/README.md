# stopbot

A small warehouse robot that must stop before obstacles. It is the system under assessment
in the [Groundcase tutorial](../TUTORIAL.md): deliberately tiny, pure Python, with a few
realistic problems left in it for Groundcase to find.

```bash
python -m pytest -q                      # unit tests (seconds)
python -m stopbot.campaign --out results # simulation campaign: every scenario, 20 seeds
```

- `stopbot/controller.py`: the braking controller
- `stopbot/sim.py`: 1-D simulation (floor friction, sensor noise and dropout, pop-up obstacles)
- `stopbot/campaign.py`: the scenario table and the campaign that writes `campaign.json`
