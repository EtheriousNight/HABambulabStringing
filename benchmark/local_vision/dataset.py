"""Read the public pilot data locally. Never contact HA or a download service."""

from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from benchmark.run_benchmark import IMAGES

CLASSES = ("clean", "stringing", "spaghetti", "warping", "layer_shift")
BENCHMARK = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Sample:
    name: str
    label: str
    data: bytes

    @property
    def digest(self):
        return hashlib.sha256(self.data).hexdigest()


def project_images():
    return [
        Sample(row["file"], row["category"], (BENCHMARK / "images" / row["file"]).read_bytes())
        for row in IMAGES
    ]


def _hcmut(path):
    # Keep one version per source image, discarding mixed labels and zits.
    with ZipFile(path) as archive:
        seen = set()
        for name in sorted(archive.namelist()):
            if "/train/labels/" not in name or not name.endswith(".txt"):
                continue
            classes = {line.split()[0] for line in archive.read(name).splitlines() if line.strip()}
            if classes not in ({b"0"}, {b"1"}):
                continue
            image = name.replace("/labels/", "/images/")[:-4] + ".jpg"
            source = image.split(".rf.")[0]
            if source not in seen:
                seen.add(source)
                label = "spaghetti" if classes == {b"0"} else "stringing"
                yield Sample("hcmut/" + Path(image).name, label, archive.read(image))


def _evenly_spaced(files, count):
    if len(files) < count:
        raise ValueError(f"Nur {len(files)} von {count} benötigten Dateien vorhanden.")
    return [files[i * len(files) // count] for i in range(count)]


def _other_sources(root):
    with ZipFile(root / "justin.zip") as archive:
        clean = sorted(n for n in archive.namelist() if n.startswith("no_defected/") and n.endswith(".jpg"))
        for name in _evenly_spaced(clean, 48):
            yield Sample("justin/" + name, "clean", archive.read(name))

    for folder, label, count in (
        ("Layer_shifting", "layer_shift", 48),
        ("Warping", "warping", 48),
        ("Stringing", "stringing", 24),
    ):
        files = sorted((root / "hu" / folder).glob("*.jpg"))
        for path in _evenly_spaced(files, count):
            if not path.stem.endswith("_aug"):
                yield Sample(f"hu/{folder}/{path.name}", label, path.read_bytes())


def _skz(path, split):
    import pyarrow.parquet as pq

    samples = []
    groups = set()
    for row in pq.read_table(path).to_pylist():
        if row["split"] != split or row["source"] != "skz-platform":
            raise ValueError(f"Unerwartete Teilmenge in {path}")
        if split == "train" and not row["training_eligible"]:
            continue
        if row["failure_types"] not in ([], ["spaghetti"]):
            continue
        # A missing annotation is only a provisional negative for this pilot.
        label = "spaghetti" if row["failure_types"] else "clean"
        sample = Sample(row["id"] + ".jpg", label, row["image"]["bytes"])
        if sample.digest != row["sha256"]:
            raise ValueError(f"Bild beschädigt: {sample.name}")
        samples.append(sample)
        groups.add(row["group"])
    return samples, groups


def _fingerprints(sample, *, all_orientations=False):
    """256-bit difference hash. Catches some resizes and flipped copies, not all crops."""
    from PIL import Image, ImageOps

    with Image.open(BytesIO(sample.data)) as image:
        image.draft("L", (128, 128))
        small = ImageOps.exif_transpose(image).convert("L").resize((64, 64))
    variants = [small]
    if all_orientations:
        variants.extend(small.transpose(op) for op in Image.Transpose)
    for variant in variants:
        pixels = variant.resize((17, 16)).tobytes()
        yield sum(
            (pixels[17 * y + x] > pixels[17 * y + x + 1]) << (16 * y + x)
            for y in range(16) for x in range(16)
        )


def prepare(root):
    """Keep both evaluation sets out of training, including SKZ profile groups."""
    skz, train_groups = _skz(root / "skz.parquet", "train")
    test, test_groups = _skz(root / "skz-test.parquet", "test")
    if train_groups & test_groups:
        raise ValueError("Überlappende SKZ-Profile zwischen Training und Test.")
    project = project_images()
    seen = {s.digest for s in project + test}
    if len(seen) != len(project) + len(test):
        raise ValueError("Doppelte Bilder im Test.")
    # Screen for shared web photos in the project benchmark. On fixed-camera
    # SKZ sequences the background dominates dHash, so use groups + SHA there.
    references = [h for s in project for h in _fingerprints(s, all_orientations=True)]
    training, excluded = [], []
    for sample in [*_hcmut(root / "hcmut.zip"), *_other_sources(root), *skz]:
        digest = sample.digest
        fingerprint = next(_fingerprints(sample))
        if digest in seen or any((fingerprint ^ h).bit_count() <= 24 for h in references):
            excluded.append(sample.name)
            continue
        seen.add(digest)
        training.append(sample)
    counts = Counter(s.label for s in training)
    if set(counts) != set(CLASSES):
        raise ValueError(f"Unvollständige Trainingsdaten: {counts}")
    return training, project, test, {
        "train": dict(counts),
        "excluded": excluded,
        "skz_train_groups": len(train_groups),
        "skz_test_groups": len(test_groups),
    }
