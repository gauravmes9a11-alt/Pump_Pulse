from __future__ import annotations

from app.simulator import SCENARIOS, build_scenario_event, generate_random_forecourt_batch


def test_all_scenarios_build_valid_events() -> None:
    for key in SCENARIOS:
        evt = build_scenario_event(key)
        assert evt.station_id
        assert evt.asset_id
        assert evt.raw_logs


def test_random_batch_count() -> None:
    batch = generate_random_forecourt_batch(count=4)
    assert len(batch) == 4
