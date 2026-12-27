"""Evaluate saved predictions without Torch. Public export never contains P1S rows."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from .compare import GLM, binary_metrics, compare
from .dataset import CLASSES


def _binary(records):
    return {name: int(p["spaghetti"] >= 0.5) for name, p in records.items()}


def _subset(truth, predicted):
    return binary_metrics(truth, {key: predicted[key] for key in truth})


def private_metrics(rows, records):
    """Report only assessable frames and time to the first correctly flagged frame."""
    predicted = _binary(records)
    by_print = defaultdict(list)
    truth = {"original": {}, "series": {}}
    for row in rows:
        if row["spaghetti"] in {"0", "1"}:
            by_print[row["print_id"]].append(row)
            truth[row["source"]][row["file"]] = int(row["spaghetti"])
    metrics = {source: _subset(labels, predicted) for source, labels in truth.items() if labels}
    metrics["all"] = _subset(truth["original"] | truth["series"], predicted)
    clean = [r["file"] for r in rows if r["source"] == "original" and r["status"] == "visible"
             and all(r[name] == "0" for name in CLASSES[1:])]
    if clean and "clean" in records[clean[0]]:
        metrics["clean_top1"] = {
            "hits": sum(max(records[k], key=records[k].get) == "clean" for k in clean),
            "total": len(clean),
        }
    events, false_alarms = {}, []
    for pid, frames in by_print.items():
        positives = sorted(datetime.fromisoformat(r["frame_utc"]) for r in frames
                           if r["spaghetti"] == "1")
        hits = [datetime.fromisoformat(r["frame_utc"]) for r in frames
                if r["spaghetti"] == "1" and predicted[r["file"]]]
        if positives:
            events[pid] = int((min(hits) - positives[0]).total_seconds()) if hits else None
        if any(r["spaghetti"] == "0" and predicted[r["file"]] for r in frames):
            false_alarms.append(pid)
    metrics.update(first_hit_seconds=events, prints=len(by_print), prints_with_fp=false_alarms)
    return metrics


def _write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def evaluate(run, pilot, output):
    baseline = compare(pilot)
    records, private = {}, {}
    rows = run["reviews"]
    for name, phases in run["predictions"].items():
        private[name] = {}
        for phase, scores in phases.items():
            subset = rows
            if phase == "held_days":
                dates = {r["print_id"][:8] for r in rows if r["spaghetti"] == "1"}
                subset = [r for r in rows if r["print_id"][:8] in dates]
                if not subset:
                    continue
            else:
                records[f"{name}_{phase}"] = scores
            private[name][phase] = private_metrics(subset, scores)

    # Reuse the original project rules and make sure the old weights reproduce the pilot.
    original = {r["file"] for r in pilot["manifest"] if r["split"] in {"skz", "project"}}
    check = compare({**pilot, "predictions": {
        name: {key: scores[key] for key in original} for name, scores in records.items()
        if set(next(iter(scores.values()))) == set(CLASSES)
    }})
    for name in pilot["predictions"]:
        for key in ("project", "skz_spaghetti"):
            if check[key][name + "_before"] != baseline[key][name]:
                raise ValueError(f"Pilot nicht reproduzierbar für {name} auf {key}.")

    groups = {"skz": {}, "validation": {}, "web": {}}
    for r in run["manifest"]:
        if r["split"] in groups:
            groups[r["split"]][r["file"]] = int(r["label"] == "spaghetti")
    old = json.loads(Path(__file__).with_name("glm_skz.json").read_text())
    extra = json.loads(Path(__file__).with_name("glm_extra.json").read_text())
    binary_metrics(groups["skz"], old)
    binary_metrics(groups["validation"] | groups["web"], extra)
    binary = {GLM: old | extra, **{name: _binary(scores) for name, scores in records.items()}}
    _write_csv(output / "public.csv", [
        {"split": split, "file": key, "spaghetti": label,
         **{name: values[key] for name, values in binary.items()}}
        for split, labels in groups.items() for key, label in labels.items()
    ])
    groups["skz_all"] = groups["skz"] | groups["validation"]
    groups["new"] = groups["validation"] | groups["web"]
    groups["all"] = groups["skz_all"] | groups["web"]
    metrics = {
        "project": check["project"], "p1s": private,
        "public": {split: {name: _subset(labels, pred) for name, pred in binary.items()}
                   for split, labels in groups.items()},
    }
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    _write_csv(output / "p1s.csv", [
        {**r, **{f"{name}_{phase}": round(scores[r["file"]]["spaghetti"], 6)
                 if r["file"] in scores else ""
                 for name, phases in run["predictions"].items() for phase, scores in phases.items()}}
        for r in rows
    ])
