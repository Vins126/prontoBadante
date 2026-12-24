"""The worker tells the monitor that it is alive (#95)."""

import httpx
import pytest
from pydantic import SecretStr

from app import worker


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []

    def get(url: str, timeout: float) -> httpx.Response:
        seen.append(url)
        return httpx.Response(200, request=httpx.Request("GET", url))

    monkeypatch.setattr(worker.httpx, "get", get)
    return seen


def test_beats_at_most_once_a_minute(calls: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [1000.0]
    monkeypatch.setattr(worker.time, "monotonic", lambda: clock[0])
    heartbeat = worker.Heartbeat("http://kuma.test/api/push/token")
    heartbeat.beat()
    clock[0] += 59
    heartbeat.beat()
    assert len(calls) == 1
    clock[0] += 1
    heartbeat.beat()
    assert calls == ["http://kuma.test/api/push/token"] * 2


def test_off_without_an_address(calls: list[str]) -> None:
    worker.Heartbeat("").beat()
    assert calls == []


def test_a_monitor_that_is_down_changes_nothing(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def refuse(url: str, timeout: float) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {url}")

    monkeypatch.setattr(worker.httpx, "get", refuse)
    monkeypatch.setattr(worker.log, "disabled", False)  # migrations in other tests disable it
    worker.Heartbeat("http://kuma.test/api/push/secret-token").beat()
    assert "ConnectError" in caplog.text
    assert "secret-token" not in caplog.text


def test_the_main_loop_beats_and_stops_with_it(
    calls: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """No thread: when the loop ends or hangs, nothing keeps telling that all is well."""
    settings = worker.get_settings().model_copy(
        update={"worker_heartbeat_url": SecretStr("http://k.test")}
    )
    monkeypatch.setattr(worker, "get_settings", lambda: settings)
    monkeypatch.setattr(worker, "_stop_on_sigterm", lambda _: None)
    monkeypatch.setattr(worker, "get_llm_client", lambda: None)

    def stop(*_: object) -> bool:
        raise KeyboardInterrupt

    monkeypatch.setattr(worker, "run_once", stop)
    with pytest.raises(KeyboardInterrupt):
        worker.main()
    assert calls == ["http://k.test"]
