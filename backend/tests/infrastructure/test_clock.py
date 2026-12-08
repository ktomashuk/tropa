from datetime import timedelta

from tropa.infrastructure.clock import SystemClock


def test_system_clock_returns_aware_utc_time() -> None:
    now = SystemClock().now()

    assert now.utcoffset() == timedelta(0)
