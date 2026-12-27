"""Score a saved local run against the project rules and the blind SKZ task."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path

from benchmark.run_benchmark import IMAGES, _expected_matches, load_summaries_from_results

from .dataset import BENCHMARK, CLASSES, project_images

GLM = "zai-glm-5-3-flash"


def project_metrics(records):
    """Match the original per-image limits, without weighting hits by self-confidence."""
    if set(records) != {image["file"] for image in IMAGES}:
        raise ValueError("Die Ergebnisse passen nicht zu den Benchmark-Bildern.")
    hits = Counter()
    missed = []
    for image in IMAGES:
        name, category = image["file"], image["category"]
        scores = records[name]
        for label in CLASSES[1:]:
            if not 0 <= scores[label + "_score"] <= 100:
                raise ValueError(f"Ungültiger Score für {name}")
        if _expected_matches(image["expected"], scores):
            hits[category] += 1
        else:
            missed.append(name)
    return {
        "hits": hits.total(),
        "total": len(IMAGES),
        "hits_by_class": {label: hits[label] for label in CLASSES},
        "missed": missed,
    }


def binary_metrics(truth, predicted):
    if not truth or set(truth) != set(predicted):
        raise ValueError("SKZ-Bilder stimmen nicht überein.")
    if not (set(truth.values()) | set(predicted.values())) <= {0, 1}:
        raise ValueError("Nur binäre Entscheidungen erlaubt.")
    counts = Counter((label, predicted[name]) for name, label in truth.items())
    return {
        "hits": counts[0, 0] + counts[1, 1], "total": len(truth),
        "tp": counts[1, 1], "fn": counts[1, 0],
        "tn": counts[0, 0], "fp": counts[0, 1],
    }


def compare(run):
    manifest = run["manifest"]
    if len({r["sha256"] for r in manifest}) != len(manifest):
        raise ValueError("Doppelte Bilder im Datensatz.")
    current = {s.name: s.digest for s in project_images()}
    saved = {r["file"]: r["sha256"] for r in manifest if r["split"] == "project"}
    if saved != current:
        raise ValueError("Der Bildbestand hat sich seit dem Training geändert.")
    summaries, _, timestamp = load_summaries_from_results(BENCHMARK / "results.json")
    glm = next(m for m in summaries if m.model == GLM)
    if len(glm.results) != len(current) or any(not r.ok for r in glm.results):
        raise ValueError("Unvollständiger GLM-Lauf.")
    project = {GLM: project_metrics({r.image_file: r.scores for r in glm.results})}
    truth = {r["file"]: {"clean": 0, "spaghetti": 1}[r["label"]]
             for r in manifest if r["split"] == "skz"}
    blind = json.loads(Path(__file__).with_name("glm_skz.json").read_text())
    skz = {GLM: binary_metrics(truth, blind)}
    if not run["predictions"] or GLM in run["predictions"]:
        raise ValueError("Lokale Modelle fehlen oder überschreiben die Referenz.")
    for model, records in run["predictions"].items():
        if set(records) != current.keys() | truth.keys():
            raise ValueError(f"Unvollständige Vorhersagen für {model}.")
        for name, probs in records.items():
            if (set(probs) != set(CLASSES) or not all(0 <= p <= 1 for p in probs.values())
                    or not math.isclose(sum(probs.values()), 1, abs_tol=1e-6)):
                raise ValueError(f"Ungültige Klassenwahrscheinlichkeiten für {name}.")
        project[model] = project_metrics({
            name: {label + "_score": round(100 * records[name][label]) for label in CLASSES[1:]}
            for name in current
        })
        skz[model] = binary_metrics(truth, {
            name: int(records[name]["spaghetti"] >= 0.5) for name in truth
        })
    return {
        "data": run["data"], "glm_benchmark_timestamp": timestamp,
        "glm_confidence_weighted_pct": round(glm.accuracy, 1),
        "project_totals": dict(Counter(image["category"] for image in IMAGES)),
        "project": project, "skz_spaghetti": skz,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    print(json.dumps(compare(json.loads(parser.parse_args().run.read_text())), indent=2))
