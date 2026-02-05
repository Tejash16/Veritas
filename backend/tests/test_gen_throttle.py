"""Generation-side RPM throttle tests — no network, monkeypatched clock.

_throttle_generate_call paces every generate call to GEN_REQUESTS_PER_MINUTE
so 4-way page concurrency cannot burst past the per-minute Vertex quota.
"""


class FakeClock:
    def __init__(self, start: float = 1000.0):
        self.now = start
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _patched_clock(monkeypatch):
    from app.services.ai import client as client_mod

    clock = FakeClock()
    monkeypatch.setattr(client_mod.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(client_mod.time, "sleep", clock.sleep)
    monkeypatch.setattr(client_mod, "_gen_next_call_at", 0.0)
    return client_mod, clock


def test_first_call_does_not_sleep(monkeypatch):
    client_mod, clock = _patched_clock(monkeypatch)

    client_mod._throttle_generate_call()

    assert clock.sleeps == []


def test_back_to_back_calls_are_spaced_by_interval(monkeypatch):
    from app.core.config import get_settings

    client_mod, clock = _patched_clock(monkeypatch)
    interval = 60.0 / max(1, get_settings().GEN_REQUESTS_PER_MINUTE)

    for _ in range(3):
        client_mod._throttle_generate_call()

    assert clock.sleeps == [interval, interval]


def test_no_sleep_when_interval_already_elapsed(monkeypatch):
    from app.core.config import get_settings

    client_mod, clock = _patched_clock(monkeypatch)
    interval = 60.0 / max(1, get_settings().GEN_REQUESTS_PER_MINUTE)

    client_mod._throttle_generate_call()
    clock.now += interval + 1
    client_mod._throttle_generate_call()

    assert clock.sleeps == []
