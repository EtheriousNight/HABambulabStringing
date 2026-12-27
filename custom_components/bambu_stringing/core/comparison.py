"""Private, bounded per-printer dataset. No Home Assistant or network access."""
from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import time
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from zipfile import ZipFile, ZipInfo


@dataclass(frozen=True)
class LocalPrediction:
    whole: float
    tiles: float
    detected: bool


@dataclass(frozen=True)
class RemotePrediction:
    stringing: int
    spaghetti: int
    warping: int
    layer_shift: int
    confidence: float
    adhesion: bool

    @classmethod
    def from_result(cls, result):
        # Never serialize the analysis object, its free text or the prompt.
        return cls(int(result.stringing_score), int(result.spaghetti_score),
                   int(result.warping_score), int(result.layer_shift_score),
                   float(result.confidence), bool(result.bed_adhesion_failure))


def _clean_jpeg(data: bytes) -> bytes:
    """Rebuild from pixels so EXIF, comments, embedded previews and trailers vanish."""
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(data)) as original:
        image = ImageOps.exif_transpose(original).convert("RGB")
    image.thumbnail((1024, 768))
    image.info.clear()
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=95)
    return buffer.getvalue()


class ComparisonStore:
    """Store one paired observation per row, retaining the newest images first."""

    def __init__(self, path: Path, retention_days: int, max_bytes: int):
        self.path = path
        self.retention_days = max(1, retention_days)
        self.max_bytes = max_bytes

    @contextmanager
    def _open(self):
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=3)) as db:
            os.chmod(self.path, 0o600)
            db.execute("PRAGMA secure_delete=ON")
            db.execute(
                "CREATE TABLE IF NOT EXISTS samples (id INTEGER PRIMARY KEY, "
                "capture_ms INTEGER, job TEXT, predictions TEXT, jpeg BLOB)"
            )
            with db:
                yield db

    def _expire(self, db):
        cutoff = int((time.time() - self.retention_days * 86400) * 1000)
        db.execute("DELETE FROM samples WHERE capture_ms < ?", (cutoff,))

    def prune(self) -> int:
        if not self.path.exists():
            return 0
        with self._open() as db:
            self._expire(db)
            return db.execute("SELECT COUNT(*) FROM samples").fetchone()[0]

    @staticmethod
    def remove(path: Path):
        for suffix in ("", "-journal", "-wal", "-shm"):
            path.with_name(path.name + suffix).unlink(missing_ok=True)

    def save(self, job: str, capture_ms: int, frame: bytes,
             local: LocalPrediction | None, remote: RemotePrediction | None,
             model: str, mode: str) -> int:
        jpeg = _clean_jpeg(frame)
        if len(jpeg) > self.max_bytes:
            raise ValueError("Bild überschreitet das Speicherlimit.")
        predictions = json.dumps({
            "local": asdict(local) if local else None,
            "remote": asdict(remote) if remote else None,
            "remote_model": model,
            "remote_mode": mode,
        }, allow_nan=False)
        with self._open() as db:
            self._expire(db)
            db.execute("INSERT INTO samples(capture_ms, job, predictions, jpeg) VALUES(?,?,?,?)",
                       (capture_ms, job, predictions, jpeg))
            # length(blob) reads the recorded size without loading the JPEG.
            db.execute("""
                DELETE FROM samples WHERE id IN (
                    SELECT id FROM (
                        SELECT id, SUM(length(jpeg)) OVER (ORDER BY id DESC) AS bytes
                        FROM samples
                    ) WHERE bytes > ?
                )
            """, (self.max_bytes,))
            return db.execute("SELECT COUNT(*) FROM samples").fetchone()[0]

    def export(self, output, model_info: dict) -> int:
        """Write a ZIP to a private file handle. No source path, names or wall clock."""
        if not self.path.exists():
            return 0
        jobs = {}
        count = 0
        cutoff = int((time.time() - self.retention_days * 86400) * 1000)
        with self._open() as db, ZipFile(output, "w") as archive:
            rows = db.execute(
                "SELECT job, capture_ms, predictions, jpeg FROM samples "
                "WHERE capture_ms >= ? ORDER BY id", (cutoff,)
            )
            manifest = io.StringIO()
            labels = io.StringIO(newline="")
            writer = csv.writer(labels)
            writer.writerow(["image", "print", "elapsed_ms", "stringing", "spaghetti",
                             "warping", "layer_shift"])
            for job, captured, predictions, jpeg in rows:
                number, first = jobs.setdefault(job, (len(jobs) + 1, captured))
                count += 1
                name = f"print_{number:04d}/frame_{count:06d}.jpg"
                # ZipInfo's fixed timestamp also avoids disclosing export time.
                archive.writestr(ZipInfo(name), jpeg)
                record = {"image": name, "print": number, "elapsed_ms": captured - first,
                          **json.loads(predictions)}
                manifest.write(json.dumps(record) + "\n")
                # Keep manual labels blank and separate from machine predictions.
                writer.writerow([name, number, captured - first, "", "", "", ""])
            archive.writestr(ZipInfo("labels.csv"), labels.getvalue())
            archive.writestr(ZipInfo("predictions.jsonl"), manifest.getvalue())
            archive.writestr(ZipInfo("dataset.json"), json.dumps({
                "schema": 1, "images": count, "prints": len(jobs),
                "local_model": model_info, "predictions_are_labels": False,
            }, indent=2))
        return count
