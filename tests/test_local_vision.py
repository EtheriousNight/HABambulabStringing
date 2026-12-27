"""Regression tests for the offline comparison, without Torch or private data."""

import pytest

from benchmark.local_vision.compare import binary_metrics, project_metrics
from benchmark.local_vision.dataset import CLASSES, _evenly_spaced, _hcmut
from benchmark.run_benchmark import IMAGES


def test_project_rules_use_labels_and_limits_instead_of_filenames():
    scores = {
        row["file"]: {label + "_score": 100 * (row["category"] == label)
                      for label in CLASSES[1:]}
        for row in IMAGES
    }
    assert project_metrics(scores)["hits"] == len(IMAGES)
    # A low shift score can be the largest score yet still miss the reference.
    scores["layer_shift_2.png"]["layer_shift_score"] = 40
    assert project_metrics(scores)["missed"] == ["layer_shift_2.png"]
    del scores["spaghetti_3.jpg"]
    with pytest.raises(ValueError):
        project_metrics(scores)


def test_blind_task_pairs_by_filename_and_requires_all_predictions():
    truth = {"a": 0, "b": 1, "c": 1}
    assert binary_metrics(truth, {"c": 0, "b": 1, "a": 1}) == {
        "hits": 1, "total": 3, "tp": 1, "tn": 0, "fp": 1, "fn": 1,
    }
    for invalid in ({"a": 0}, {"a": 0, "b": 1, "c": 2}):
        with pytest.raises(ValueError):
            binary_metrics(truth, invalid)


def test_training_split_excludes_mixed_labels_and_duplicate_variants(tmp_path):
    from zipfile import ZipFile

    path = tmp_path / "source.zip"
    with ZipFile(path, "w") as archive:
        for name, labels in [
            ("train/one.rf.1", "1 0 0 0 0"), ("train/one.rf.2", "1 0 0 0 0"),
            ("test/two.rf.1", "0 0 0 0 0"), ("train/three.rf.1", "0 0 0 0 0\n1 0 0 0 0"),
        ]:
            split, stem = name.split("/")
            archive.writestr(f"data/{split}/labels/{stem}.txt", labels)
            archive.writestr(f"data/{split}/images/{stem}.jpg", b"sample")
    assert [(s.name, s.label) for s in _hcmut(path)] == [("hcmut/one.rf.1.jpg", "stringing")]


def test_even_sampling_does_not_duplicate_missing_files():
    assert _evenly_spaced(list(range(10)), 3) == [0, 3, 6]
    with pytest.raises(ValueError):
        _evenly_spaced([0], 2)


def test_shared_skz_profile_stops_training(monkeypatch, tmp_path):
    from benchmark.local_vision import dataset

    monkeypatch.setattr(dataset, "_skz", lambda path, split: ([], {"common"}))
    with pytest.raises(ValueError, match="SKZ-Profile"):
        dataset.prepare(tmp_path)


def test_manifest_rejects_repeated_image_content():
    from benchmark.local_vision.compare import compare

    duplicate = {"file": "a.jpg", "split": "train", "sha256": "same"}
    with pytest.raises(ValueError, match="Doppelte Bilder"):
        compare({"manifest": [duplicate, {**duplicate, "file": "b.jpg", "split": "skz"}]})


def _review(name, group, **changes):
    return {"file": name, "print_group": group, "print_id": group,
            "source": "original", "status": "visible", "frame_utc": "2026-12-27T09:00:00",
            **dict.fromkeys(CLASSES[1:], "0"), **changes}


def test_p1s_training_requires_single_class_and_clear_original():
    from benchmark.local_vision.retrain import training_label

    assert training_label(_review("a", "1")) == "clean"
    assert training_label(_review("a", "1", spaghetti="1")) == "spaghetti"
    for changes in ({"spaghetti": "1", "warping": "1"}, {"stringing": "?"},
                    {"status": "empty"}, {"status": "dark"}, {"source": "series"}):
        assert training_label(_review("a", "1", **changes)) is None
    with pytest.raises(ValueError):
        training_label(_review("a", "1", spaghetti=""))


def test_p1s_folds_exclude_whole_retries_and_all_series_from_training():
    from benchmark.local_vision.retrain import folds

    rows = [_review("a", "1"), _review("b", "1", print_id="retry"),
            _review("c", "1", source="series"), _review("d", "2"),
            _review("e", "3", spaghetti="?")]
    assert list(folds(rows, lambda r: r["print_group"])) == [
        ([3], [0, 1, 2]), ([0, 1], [3]), ([0, 1, 3], [4]),
    ]


def test_delay_counts_only_confirmed_hits_and_keeps_missed_prints():
    from benchmark.local_vision.evaluation import private_metrics

    rows = [
        _review("a", "1", spaghetti="1", source="series", frame_utc="2026-12-27T09:00:45"),
        _review("b", "1", spaghetti="1"),
        _review("c", "1", spaghetti="?"),
        _review("d", "2", spaghetti="1"),
        _review("e", "3", stringing="?"),
    ]
    scores = {name: {"spaghetti": p} for name, p in zip("abcde", [0.5, 0.1, 1, 0.2, 0.9])}
    result = private_metrics(rows, scores)
    assert result["first_hit_seconds"] == {"1": 45, "2": None}
    assert result["prints_with_fp"] == ["3"]
    assert result["all"] == {"hits": 1, "total": 4, "fp": 1, "fn": 2, "tp": 1, "tn": 0}


def test_duplicate_profile_suffixes_and_web_train_stems_are_excluded(tmp_path):
    from zipfile import ZipFile

    from benchmark.local_vision.expanded import profile, web_extension

    assert profile("profile_1_(12)") == profile("profile_1")
    assert profile("profile_1") != profile("profile_2")
    with ZipFile(tmp_path / "hcmut.zip", "w") as archive:
        archive.writestr("root/train/images/object_cropped2.rf.10.jpg", b"train")
        archive.writestr("root/valid/labels/object.rf.33.txt", b"0 0 0 0 0")
        archive.writestr("root/test/labels/object_cropped1.rf.55.txt", b"1 0 0 0 0")
    assert list(web_extension(tmp_path, [])) == []


def test_binary_specialist_preserves_class_mass_with_missing_local_positives():
    from benchmark.local_vision.specialist import balanced_weights

    assert balanced_weights([0, 0, 0, 1], [False, True, True, False]) == [
        0.25, 0.125, 0.125, 0.5,
    ]
    assert balanced_weights([0, 1, 1, 1], [False, True, False, False]) == [
        0.5, 0.25, 0.125, 0.125,
    ]


def test_private_review_rejects_reassigned_group_or_tampered_photo(tmp_path):
    import csv
    import hashlib

    from benchmark.local_vision.retrain import load_reviews

    pid = "20261227-090000"
    photo = f"{pid}/frame_{pid}.jpg"
    (tmp_path / pid).mkdir()
    (tmp_path / photo).write_bytes(b"frame")
    row = _review(photo, "group", print_id=pid, sha256=hashlib.sha256(b"frame").hexdigest())

    def save(rows):
        with (tmp_path / "bewertungen.csv").open("w", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=row.keys())
            writer.writeheader()
            writer.writerows(rows)

    save([row, {**row, "print_group": "other"}])
    with pytest.raises(ValueError, match="Druckgruppe"):
        load_reviews(tmp_path)
    save([row])
    assert load_reviews(tmp_path)[1][0].label == "clean"
    (tmp_path / photo).write_bytes(b"other")
    with pytest.raises(ValueError, match="Prüfsumme"):
        load_reviews(tmp_path)


def test_published_comparison_matches_blind_answers_and_has_no_private_rows():
    import csv
    import json
    from collections import Counter
    from pathlib import Path

    from benchmark.local_vision.compare import GLM

    folder = Path(__file__).resolve().parents[1] / "benchmark" / "local_vision"
    with (folder / "spaghetti_107.csv").open(newline="") as file:
        rows = list(csv.DictReader(file))
    assert Counter(row["split"] for row in rows) == {"skz": 26, "validation": 48, "web": 33}
    blind = json.loads((folder / "glm_skz.json").read_text())
    extra = json.loads((folder / "glm_extra.json").read_text())
    assert len(blind.keys() | extra.keys()) == len(rows)
    assert {row["file"]: int(row[GLM]) for row in rows} == blind | extra
    truth = {row["file"]: int(row["spaghetti"]) for row in rows}
    assert binary_metrics(truth, blind | extra)["hits"] == 100
    for model in ("efficientnet_b0_after", "convnext_tiny_after", "specialist_after"):
        predictions = {row["file"]: int(row[model]) for row in rows}
        assert binary_metrics(truth, predictions)["hits"] == 102
