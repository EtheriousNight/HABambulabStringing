"""Additional public camera and web photos for a blind spaghetti comparison."""

from __future__ import annotations

import re
from pathlib import Path
from zipfile import ZipFile

from .dataset import Sample, _fingerprints


def profile(name: str) -> str:
    """Group repeated SKZ profiles such as '..._(1)' with the original."""
    return re.sub(r"_\(\d+\)$", "", name)


def skz_extension(root: Path):
    import pyarrow.parquet as pq

    def profiles(filename):
        table = pq.read_table(root / filename, columns=["group"])
        return {profile(group) for group in table["group"].to_pylist()}

    train, test = profiles("skz.parquet"), profiles("skz-test.parquet")
    if train & test:
        raise ValueError("Überlappende SKZ-Profile nach Normalisierung.")
    used = train | test
    for row in pq.read_table(root / "skz-validation.parquet").to_pylist():
        if row["split"] != "validation" or row["source"] != "skz-platform":
            raise ValueError("Unerwartete SKZ-Daten.")
        if profile(row["group"]) in used:
            continue
        # The task is binary. Other annotated defects are spaghetti negatives.
        label = "spaghetti" if "spaghetti" in row["failure_types"] else "no_spaghetti"
        sample = Sample(row["id"] + ".jpg", label, row["image"]["bytes"])
        if sample.digest != row["sha256"]:
            raise ValueError(f"SKZ-Prüfsumme falsch für {sample.name}")
        yield sample


def web_extension(root: Path, references: list[Sample]):
    """Keep distinct source photos, excluding the train split and project images."""
    def source(name):
        return Path(name).name.split(".rf.")[0].split("_cropped")[0]

    hashes = [next(_fingerprints(s)) for s in references]
    with ZipFile(root / "hcmut.zip") as archive:
        files = sorted(archive.namelist())
        seen = {source(n) for n in files if "/train/images/" in n}
        for name in files:
            if not name.endswith(".txt") or not ("/valid/labels/" in name or "/test/labels/" in name):
                continue
            if source(name) in seen:
                continue
            classes = {line.split()[0] for line in archive.read(name).splitlines() if line.strip()}
            if classes not in ({b"0"}, {b"1"}):
                continue
            seen.add(source(name))
            data = archive.read(name.replace("/labels/", "/images/")[:-4] + ".jpg")
            label = "spaghetti" if classes == {b"0"} else "stringing"
            sample = Sample(name, label, data)
            variants = list(_fingerprints(sample, all_orientations=True))
            if any((a ^ b).bit_count() <= 24 for a in variants for b in hashes):
                continue
            hashes.append(variants[0])
            yield Sample(sample.digest[:16] + ".jpg", label, data)
