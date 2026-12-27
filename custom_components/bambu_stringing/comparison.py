"""Optional observation pipeline. It cannot issue notifications or control a printer."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    COMPARISON_MAX_BYTES, COMPARISON_MODEL, COMPARISON_RETRY_SECONDS,
    COMPARISON_TILE_THRESHOLD, COMPARISON_TIMEOUT, COMPARISON_WHOLE_THRESHOLD,
    DOMAIN, LOGGER,
)
from .core import convnext
from .core.comparison import ComparisonStore, LocalPrediction, RemotePrediction


def storage_path(hass, entry_id: str) -> Path:
    return Path(hass.config.config_dir) / DOMAIN / "comparison" / f"{entry_id}.sqlite3"


def model_info() -> dict:
    return {"name": COMPARISON_MODEL, "whole_threshold": COMPARISON_WHOLE_THRESHOLD,
            "tiles_threshold": COMPARISON_TILE_THRESHOLD, "rule": "whole > threshold OR tiles > threshold"}


async def _download(hass, path: Path) -> None:
    """No camera or HA configuration is sent with this fixed request."""
    await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True, mode=0o700)
    temp = await asyncio.to_thread(tempfile.NamedTemporaryFile, dir=path.parent, delete=False)
    tmp = Path(temp.name)
    try:
        try:
            url = convnext.BACKBONE_URL
            mirror = "https://download-r2.pytorch.org/models/" + convnext.BACKBONE_NAME
            session = async_get_clientsession(hass)
            while True:
                async with session.get(url, allow_redirects=False, timeout=180) as response:
                    if (url != mirror and response.status in (301, 302, 307, 308)
                            and response.headers.get("Location") == mirror):
                        url = mirror
                        continue
                    if response.status != 200:
                        raise ValueError(f"HTTP {response.status}")
                    size = 0
                    async for chunk in response.content.iter_chunked(512 * 1024):
                        size += len(chunk)
                        if size > convnext.BACKBONE_BYTES:
                            raise ValueError("Modelldatei zu groß.")
                        await asyncio.to_thread(temp.write, chunk)
                    break
        finally:
            await asyncio.to_thread(temp.close)
        if not await asyncio.to_thread(convnext.verified, tmp):
            raise ValueError("Prüfsumme der Modelldatei stimmt nicht.")
        await asyncio.to_thread(tmp.replace, path)
    finally:
        await asyncio.to_thread(tmp.unlink, missing_ok=True)


async def _infer(path: Path, frame: bytes) -> LocalPrediction:
    """Limit CPU concurrency and isolate native libraries from Home Assistant."""
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-I", convnext.__file__, str(path),
        env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1",
             "MKL_NUM_THREADS": "1", "BLIS_NUM_THREADS": "1"},
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        async with asyncio.timeout(COMPARISON_TIMEOUT):
            stdout, stderr = await process.communicate(frame)
    finally:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            await process.wait()
    if process.returncode:
        LOGGER.debug("Lokaler Vergleichsprozess: %s", stderr[-500:].decode(errors="replace"))
        raise ValueError(f"Modellprozess beendet mit Code {process.returncode}")
    whole, tiles = json.loads(stdout)
    if not (0 <= whole <= 1 and 0 <= tiles <= 1):
        raise ValueError("Ungültige lokale Vorhersage.")
    return LocalPrediction(whole, tiles, whole > COMPARISON_WHOLE_THRESHOLD
                           or tiles > COMPARISON_TILE_THRESHOLD)


class ComparisonModel:
    """One inference at a time across all printers, including first download."""

    def __init__(self, hass):
        self.hass = hass
        self.path = Path(hass.config.config_dir) / DOMAIN / "models" / convnext.BACKBONE_NAME
        self.lock = asyncio.Lock()
        self.ready = False
        self.retry_at = 0.0

    async def predict(self, frame: bytes) -> LocalPrediction | None:
        async with self.lock:
            if time.monotonic() < self.retry_at:
                return None
            try:
                if not self.ready:
                    if not await asyncio.to_thread(convnext.verified, self.path):
                        await _download(self.hass, self.path)
                    self.ready = True
                return await _infer(self.path, frame)
            except Exception as err:
                self.ready = False
                self.retry_at = time.monotonic() + COMPARISON_RETRY_SECONDS
                LOGGER.warning("Lokale Auswertung fehlgeschlagen (%s). Bilder werden "
                               "weiter gesammelt, neuer Versuch in %s s.", err,
                               COMPARISON_RETRY_SECONDS)
                return None


@dataclass
class Capture:
    job: str
    frame: bytes
    captured: int
    model: str
    mode: str
    remote: asyncio.Future


class ComparisonMonitor:
    """Correlate the two independent results by capture, never by wall-clock second."""

    def __init__(self, hass, entry, retention_days, notify):
        self.hass = hass
        self.entry = entry
        self.notify = notify
        self.store = ComparisonStore(storage_path(hass, entry.entry_id), retention_days,
                                     COMPARISON_MAX_BYTES)
        state = hass.data[DOMAIN]
        if "comparison_model" not in state:
            state["comparison_model"] = ComparisonModel(hass)
        self.model = state["comparison_model"]
        self.queue = asyncio.Queue(maxsize=2)
        self.task = None
        self.count = 0
        self.dropped = 0
        self.status = "waiting"
        self.last_local = None
        self.last_remote = None
        self.exporting = False

    def start(self):
        self.task = self.entry.async_create_background_task(
            self.hass, self._run(), f"{DOMAIN}_{self.entry.entry_id}_comparison"
        )

    async def stop(self):
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None

    def submit(self, job: str, frame: bytes, model: str, mode: str) -> Capture | None:
        if self.queue.full():
            self.dropped += 1
            return None
        sample = Capture(job, frame, time.time_ns() // 1_000_000, model, mode,
                         asyncio.get_running_loop().create_future())
        self.queue.put_nowait(sample)
        return sample

    async def _store_job(self, fn, *args):
        # A reload that revokes consent must wait for an outstanding DB write.
        task = asyncio.create_task(asyncio.to_thread(fn, *args))
        try:
            self.count = await asyncio.shield(task)
        except asyncio.CancelledError:
            await asyncio.gather(task, return_exceptions=True)
            raise

    async def _run(self):
        while True:
            try:
                await self._store_job(self.store.prune)
                self.notify()
                while True:
                    try:
                        sample = await asyncio.wait_for(self.queue.get(), timeout=3600)
                    except TimeoutError:
                        break
                    try:
                        local = await self.model.predict(sample.frame)
                        result = await sample.remote
                        remote = RemotePrediction.from_result(result) if result else None
                        await self._store_job(
                            self.store.save, sample.job, sample.captured, sample.frame,
                            local, remote, sample.model, sample.mode,
                        )
                        self.last_local, self.last_remote = local, remote
                        self.status = "ok" if local else "model_unavailable"
                        self.notify()
                    finally:
                        self.queue.task_done()
            except Exception as err:
                self.status = "storage_error"
                self.dropped += 1
                LOGGER.warning("Vergleichsdaten konnten nicht verarbeitet werden: %s", err)
                self.notify()
                await asyncio.sleep(5)


async def remove_collection(hass, entry_id):
    """Also clean up after disabling comparison while HA was offline."""
    path = storage_path(hass, entry_id)
    try:
        await asyncio.to_thread(ComparisonStore.remove, path)
    except OSError as err:
        LOGGER.error("Vergleichsdaten konnten nicht gelöscht werden: %s", err)
