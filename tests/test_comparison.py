"""Private dataset boundary, retention and deployable model format."""
import csv
import io
import json
from pathlib import Path
import time
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from bs_core.comparison import ComparisonStore, LocalPrediction, RemotePrediction
from bs_core import convnext


@pytest.fixture
def photo():
    image = pytest.importorskip("PIL.Image")
    buf = io.BytesIO()
    exif = image.Exif()
    exif[270] = "private-example"
    image.new("RGB", (36, 20), "orange").save(buf, "JPEG", exif=exif)
    return buf.getvalue() + b"private-example"


def test_export_has_only_scores_relative_times_and_clean_pixels(tmp_path, photo):
    image = pytest.importorskip("PIL.Image")
    store = ComparisonStore(tmp_path / "secret-printer.sqlite3", 3, 10_000)
    remote = RemotePrediction.from_result(SimpleNamespace(
        stringing_score=1, spaghetti_score=20, warping_score=3, layer_shift_score=0,
        bed_adhesion_failure=False, confidence=0.95, reasoning="private-example",
        observations="secret-printer", api_key="private-example",
    ))
    local = LocalPrediction(0.9, 0.99999, True)
    now = int(time.time() * 1000)
    store.save("sensitive-job", now - 45000, photo, local, remote, "model", "single")
    store.save("sensitive-job", now, photo, None, remote, "model", "single")
    store.save("private-job", now, photo, local, None, "model", "single")
    output = io.BytesIO()
    assert store.export(output, {}) == 3
    assert (store.path.stat().st_mode & 0o077) == 0
    for secret in (b"secret-printer", b"sensitive-job", b"private-", str(now).encode()):
        assert secret not in output.getvalue()
    with ZipFile(output) as z:
        records = [json.loads(row) for row in z.read("predictions.jsonl").splitlines()]
        assert json.loads(z.read("dataset.json"))["predictions_are_labels"] is False
        labels = list(csv.DictReader(io.StringIO(z.read("labels.csv").decode())))
        assert [r["image"] for r in labels] == [r["image"] for r in records]
        assert all(not row[name] for row in labels
                   for name in ("spaghetti", "stringing", "warping", "layer_shift"))
        assert [r["print"] for r in records] == [1, 1, 2]
        assert [r["elapsed_ms"] for r in records] == [0, 45000, 0]
        assert records[0]["remote"]["spaghetti"] == 20
        assert records[0]["local"]["tiles"] == 0.99999
        assert records[1]["local"] is None and records[2]["remote"] is None
        for row in records:
            assert not image.open(io.BytesIO(z.read(row["image"]))).getexif()
            assert z.getinfo(row["image"]).date_time == (1980, 1, 1, 0, 0, 0)


def test_archive_is_bounded_and_revocation_does_not_touch_other_printers(tmp_path, photo):
    from bs_core.comparison import _clean_jpeg

    limit = len(_clean_jpeg(photo))
    a = ComparisonStore(tmp_path / "a.sqlite3", 1, limit)
    b = ComparisonStore(tmp_path / "b.sqlite3", 1, limit)
    assert a.export(io.BytesIO(), {}) == 0 and not a.path.exists()
    now = int(time.time() * 1000)
    assert a.save("a", now, photo, None, None, "old", "single") == 1
    assert a.save("b", now, photo, None, None, "new", "single") == 1
    b.save("b", now, photo, None, None, "other", "single")
    output = io.BytesIO()
    assert a.export(output, {}) == 1
    assert b'"new"' in output.getvalue() and b'"old"' not in output.getvalue()
    ComparisonStore.remove(a.path)
    assert not a.path.exists() and b.prune() == 1


def test_expired_data_excluded_even_before_periodic_pruning(tmp_path, photo, monkeypatch):
    store = ComparisonStore(tmp_path / "storage.sqlite3", 2, 10_000)
    now = time.time()
    store.save("p", int(now * 1000), photo, None, None, "m", "single")
    monkeypatch.setattr("bs_core.comparison.time.time", lambda: now + 3*86400)
    assert store.export(io.BytesIO(), {}) == 0
    assert store.prune() == 0


def test_model_rejects_modified_file_and_head_is_numeric(tmp_path, monkeypatch):
    np = pytest.importorskip("numpy")
    path = tmp_path / "bad.pth"
    path.write_bytes(b"not-the-model")
    monkeypatch.setattr(convnext, "BACKBONE_BYTES", path.stat().st_size)
    assert not convnext.verified(path)
    with pytest.raises(ValueError):
        convnext._load(path)
    with np.load(Path(convnext.__file__).with_name("convnext_head.npz"), allow_pickle=False) as head:
        assert head["1.weight"].shape == (128, 768)
        assert head["4.weight"].shape == (5, 128)
        assert all(np.isfinite(head[name]).all() for name in head.files)
