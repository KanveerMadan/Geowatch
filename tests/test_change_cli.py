"""Change-only CLI uses the production history and grid with offline observations."""
import json

import pytest

from analysis import change_cli as cli
from tests.test_change_history_api import Acquisitions


def _run(path, *extra):
    return ["run", "--bbox", "72.901", "19.013", "72.905", "19.017",
            "--start", "2026-01-01", "--end", "2026-03-31",
            "--sources", "sentinel2", "--out", str(path), *extra]


def _provider(monkeypatch, calls, partial=False):
    def open_source(layer, start, end, **kwargs):
        calls.append((layer, start, end, kwargs))
        return Acquisitions(layer, start, end, partial=partial)
    monkeypatch.setattr("vector.change_observations.open_history", open_source)
    def unexpected(*args, **kwargs):
        pytest.fail("standalone change invoked the full pipeline or road loader")
    monkeypatch.setattr("analysis.run.run_analysis", unexpected)
    monkeypatch.setattr("vector.roads.load_road_layer", unexpected)


def test_retryable_failure_and_exclusive_publish(tmp_path, monkeypatch):
    out = tmp_path / "result"
    _provider(monkeypatch, [], partial=True)
    with pytest.raises(SystemExit):
        cli.main(_run(out))
    assert list(tmp_path.iterdir()) == []
    _provider(monkeypatch, [])
    cli.main(_run(out))
    assert (out / "summary.json").is_file()
    other = tmp_path / "other"
    other.mkdir()
    # Even an empty directory created by another writer is preserved.
    with pytest.raises(FileExistsError):
        cli._publish_directory(out, other)
    assert (out / "history.sqlite").is_file() and not list(other.iterdir())


def test_bad_bounds_fail_before_network_or_writes(tmp_path, monkeypatch):
    calls = []
    _provider(monkeypatch, calls)
    args = _run(tmp_path / "archive")
    args[2:6] = ["-1", "0", "1", "10"]
    with pytest.raises(SystemExit):
        cli.main(args)
    assert not calls and not list(tmp_path.iterdir())
