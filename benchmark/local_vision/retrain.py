"""Refit the pilot heads, keeping whole P1S print groups out of each local test."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from .dataset import CLASSES, Sample, prepare
from .expanded import skz_extension, web_extension
from .specialist import fit_binary


def training_label(row):
    """Use only fully reviewed, unambiguous single-class original frames."""
    labels = [row[name] for name in CLASSES[1:]]
    if row["source"] not in {"original", "series"} or not set(labels) <= {"0", "1", "?"}:
        raise ValueError(f"Ungültige Bewertung für {row['file']}")
    if row["source"] != "original" or row["status"] != "visible" or "?" in labels:
        return None
    if labels.count("1") > 1:
        return None
    return CLASSES[1:][labels.index("1")] if "1" in labels else "clean"


def load_reviews(folder):
    with (folder / "bewertungen.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    samples, groups = [], {}
    for row in rows:
        pid, group = row["print_id"], row["print_group"]
        if not pid or not group or groups.setdefault(pid, group) != group:
            raise ValueError(f"Widersprüchliche Druckgruppe für {pid}")
        timestamp = datetime.fromisoformat(row["frame_utc"])
        path = Path(row["file"])
        prefix = ("series", pid) if row["source"] == "series" else (pid,)
        if (path.parts != (*prefix, timestamp.strftime("frame_%Y%m%d-%H%M%S.jpg"))
                or not (folder / path).resolve().is_relative_to(folder.resolve())):
            raise ValueError(f"Bild passt nicht zur Druck-ID und Uhrzeit: {path}")
        sample = Sample(row["file"], training_label(row) or "unscored", (folder / path).read_bytes())
        if sample.digest != row["sha256"]:
            raise ValueError(f"Prüfsumme falsch für {path}")
        samples.append(sample)
    if not any(s.label in CLASSES for s in samples):
        raise ValueError("Keine geeigneten P1S-Trainingsbilder.")
    return rows, samples


def folds(rows, group_key):
    """Indices relative to the P1S array. No series frames enter the fit."""
    trainable = [i for i, row in enumerate(rows) if training_label(row)]
    keys = [group_key(row) for row in rows]
    for key in sorted(set(keys)):
        yield ([i for i in trainable if keys[i] != key],
               [i for i, value in enumerate(keys) if value == key])


def predict(name, x, train, public, private, rows, pilot, output, *, binary=False):
    import torch

    from .train import classifier, fit

    def scores(head, indices):
        with torch.no_grad():
            logits = head(x[indices])
            if binary:
                values = logits.sigmoid().flatten().tolist()
                return {samples[i].name: {"spaghetti": p}
                        for i, p in zip(indices, values, strict=True)}
            probs = logits.softmax(dim=1).tolist()
        return {samples[i].name: dict(zip(CLASSES, p, strict=True))
                for i, p in zip(indices, probs, strict=True)}

    samples = train + public + private
    offset = len(train) + len(public)
    base = list(range(len(train)))

    def refit(extra):
        indices = base + [offset + i for i in extra]
        labels = [samples[i].label for i in indices]
        if binary:
            return fit_binary(x[indices], labels, [i >= offset for i in indices])
        return fit(x[indices], labels)

    result = {}
    if not binary:
        old = classifier(x.shape[1])
        old.load_state_dict(torch.load(pilot / f"{name}.pt", map_location="cpu", weights_only=True))
        result["before"] = scores(old.eval(), list(range(len(train), len(samples))))
    full = refit([i for i, s in enumerate(private) if s.label in CLASSES])
    torch.save(full.state_dict(), output / f"{name}.pt")
    after = scores(full, list(range(len(train), offset)))
    # Only use out-of-group scores for private images, including dense sequences.
    for extra, test in folds(rows, lambda r: r["print_group"]):
        after.update(scores(refit(extra), [offset + i for i in test]))
    # Hold the entire date of each failure out as well, in case of reprints.
    days = {r["print_id"][:8] for r in rows if r["spaghetti"] == "1"}
    held_days = {}
    for extra, test in folds(rows, lambda r: r["print_id"][:8]):
        if rows[test[0]]["print_id"][:8] in days:
            held_days.update(scores(refit(extra), [offset + i for i in test]))
    return {**result, "after": after, "held_days": held_days}


def run(root, output):
    import torch

    from .evaluation import evaluate
    from .train import BACKBONES, features

    torch.set_num_threads(4)
    pilot = root / "pilot"
    previous = json.loads((pilot / "run.json").read_text())
    train, project, skz, _ = prepare(root)
    groups = {"train": train, "project": project, "skz": skz}
    manifest = [{"split": key, "file": s.name, "label": s.label, "sha256": s.digest}
                for key, items in groups.items() for s in items]
    if manifest != previous["manifest"]:
        raise ValueError("Trainings- oder Testbestand weicht vom Pilotversuch ab.")
    extra = list(skz_extension(root))
    web = list(web_extension(root, project + train))
    rows, private = load_reviews(root / "p1s")
    public = project + skz + extra + web
    samples = train + public + private
    digests = [s.digest for s in samples]
    if len(set(digests)) != len(samples) or len({s.name for s in samples}) != len(samples):
        raise ValueError("Doppelte Bilder oder Dateinamen.")
    manifest.extend({"split": key, "file": s.name, "label": s.label, "sha256": s.digest}
                    for key, items in (("validation", extra), ("web", web), ("p1s", private))
                    for s in items)
    output.mkdir(parents=True, exist_ok=False)
    print("P1S-Training", Counter(s.label for s in private if s.label in CLASSES), flush=True)
    predictions, normalized = {}, []
    for name in BACKBONES:
        print(f"Trainiere {name} …", flush=True)
        x = features(name, samples)
        predictions[name] = predict(name, x, train, public, private, rows, pilot, output)
        normalized.append(torch.nn.functional.normalize(x, dim=1))
    predictions["specialist"] = predict(
        "specialist", torch.cat(normalized, dim=1), train, public, private, rows, pilot, output,
        binary=True,
    )
    data = {"manifest": manifest, "reviews": rows, "predictions": predictions}
    (output / "run.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    evaluate(data, previous, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.data, args.output)
