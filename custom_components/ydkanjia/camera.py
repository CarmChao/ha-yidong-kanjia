"""Latest-frame MJPEG preview and a separate Home Assistant A/V stream."""

import asyncio
import io
import threading
from datetime import timedelta
from time import monotonic

import av
import certifi
from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval


class Preview:
    """Share one decoder across viewers, process frames only while requested."""

    def __init__(self, device):
        self.device = device
        self.stop = threading.Event()
        self.ready = asyncio.Event()
        self.frame = None
        self.last_request = 0
        self.task = None
        self.retry_at = 0

    def publish(self, raw):
        if not self.stop.is_set():
            self.frame = (monotonic(), raw)
            self.ready.set()

    def decode(self, url):
        with av.open(
            url,
            options={
                "tls_verify": "1",
                "ca_file": certifi.where(),
                "probesize": "48000",
                "analyzeduration": "150000",
            },
            timeout=(6, 3),
        ) as media:
            stream = media.streams.video[0]
            stream.codec_context.thread_count = 1
            last = 0
            baseline = None
            for frame in media.decode(video=0):
                now = monotonic()
                if self.stop.is_set() or now - self.last_request > 4:
                    return
                if frame.time is not None:
                    offset = now - frame.time
                    baseline = offset if baseline is None else min(baseline, offset)
                    if offset - baseline > 1.5:
                        return
                if now - last < 0.09:
                    continue
                last = now
                width = min(960, frame.width)
                img = frame.to_image(
                    width=width, height=round(width * frame.height / frame.width)
                )
                out = io.BytesIO()
                img.save(out, format="JPEG", quality=78)
                self.device.hass.loop.call_soon_threadsafe(self.publish, out.getvalue())

    async def worker(self):
        try:
            url = await self.device.source()
            if not self.stop.is_set():
                await self.device.hass.async_add_executor_job(self.decode, url)
        except (
            HomeAssistantError,
            OSError,
            ValueError,
            av.error.FFmpegError,
            IndexError,
        ):
            self.device.valid_until = 0
            self.retry_at = monotonic() + 3
        finally:
            self.ready.set()

    async def get(self):
        self.last_request = monotonic()
        if self.stop.is_set() or self.last_request < self.retry_at:
            return None
        if self.task is None or self.task.done():
            self.ready.clear()
            self.frame = None
            self.task = self.device.hass.async_create_background_task(
                self.worker(), "ydkanjia preview"
            )
        if not self.frame or monotonic() - self.frame[0] > 1:
            self.ready.clear()
            try:
                async with asyncio.timeout(8):
                    await self.ready.wait()
            except TimeoutError:
                return None
        return self.frame[1] if self.frame and monotonic() - self.frame[0] < 1 else None

    async def close(self):
        self.stop.set()
        if self.task:
            await self.task


async def async_setup_entry(hass, entry, async_add_entities):
    entities = []
    for device in entry.runtime_data:
        preview = Preview(device)
        device.preview = preview
        entities.extend([View(device, preview, False), View(device, preview, True)])
    async_add_entities(entities)


class View(Camera):
    _attr_has_entity_name = True
    _attr_frame_interval = 0.1

    def __init__(self, device, preview, native):
        super().__init__()
        self.device = device
        self.preview = preview
        self.native = native
        key = "live" if native else "preview"
        self._attr_unique_id = f"{device.uid}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = device.info
        if native:
            self._attr_supported_features = CameraEntityFeature.STREAM

    async def async_camera_image(self, width=None, height=None):
        return await self.preview.get()

    async def stream_source(self):
        return await self.device.source() if self.native else None

    async def async_create_stream(self):
        if not self.native:
            return None
        url = await self.device.source()
        if self.stream and self.stream.source != url:
            self.stream.update_source(url)
        return await super().async_create_stream()

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_time_interval(self.hass, self.maintain, timedelta(seconds=25))
        )

    async def maintain(self, now):
        streaming = self.stream and self.stream.outputs()
        viewing = monotonic() - self.preview.last_request < 5
        if not streaming and not viewing:
            return
        if not self.native and self.device.valid_until > monotonic() + 18:
            return
        if self.native and not streaming:
            return
        if self.stream and not self.stream.available:
            self.device.valid_until = 0
        if not await self.device.keep():
            try:
                url = await self.device.source()
            except HomeAssistantError:
                return
            if streaming:
                self.stream.update_source(url)

    async def async_will_remove_from_hass(self):
        if self.stream:
            await self.stream.stop()
        await super().async_will_remove_from_hass()
