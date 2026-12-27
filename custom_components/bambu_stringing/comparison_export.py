"""Private ZIP downloads via Home Assistant's short-lived signed paths."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import tempfile

from aiohttp import web
from homeassistant.components.http import HomeAssistantView, KEY_HASS_USER
from homeassistant.components.http.auth import async_sign_path

from .comparison import model_info
from .const import DOMAIN


def download_path(hass, entry_id):
    return async_sign_path(
        hass, ComparisonDownload.url.format(entry_id=entry_id), timedelta(minutes=5)
    )


class ComparisonDownload(HomeAssistantView):
    url = "/api/bambu_stringing/comparison/{entry_id}/images.zip"
    name = "api:bambu_stringing:comparison"
    requires_auth = True

    def __init__(self, hass):
        self.hass = hass

    async def get(self, request, entry_id):
        user = request.get(KEY_HASS_USER)
        if not user or not user.is_admin:
            raise web.HTTPForbidden()
        runtimes = self.hass.data[DOMAIN]["runtimes"]
        runtime = runtimes.get(entry_id)
        if not runtime or runtime.comparison is None:
            raise web.HTTPNotFound()
        monitor = runtime.comparison
        if monitor.exporting:
            raise web.HTTPConflict(text="Ein Export läuft bereits.")
        monitor.exporting = True
        try:
            if not monitor.count:
                raise web.HTTPNotFound(text="Noch keine Vergleichsbilder vorhanden.")
            # TemporaryFile has no public URL and is closed even for aborted transfers.
            output = await asyncio.to_thread(tempfile.TemporaryFile, dir=monitor.store.path.parent)
            try:
                count = await asyncio.to_thread(monitor.store.export, output, model_info())
                if not count or runtimes.get(entry_id) is not runtime:
                    raise web.HTTPNotFound(text="Keine aktuellen Vergleichsbilder vorhanden.")
                response = web.StreamResponse(headers={
                    "Content-Type": "application/zip",
                    "Content-Disposition": 'attachment; filename="bambu-comparison.zip"',
                    "Cache-Control": "private, no-store",
                    "Referrer-Policy": "no-referrer",
                    "X-Content-Type-Options": "nosniff",
                })
                await asyncio.to_thread(output.seek, 0)
                await response.prepare(request)
                while chunk := await asyncio.to_thread(output.read, 256 * 1024):
                    await response.write(chunk)
                await response.write_eof()
                return response
            finally:
                await asyncio.to_thread(output.close)
        finally:
            monitor.exporting = False
