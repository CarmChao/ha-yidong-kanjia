"""Boot a disposable HA instance, configure, reload, and unload the integration."""

import asyncio
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from homeassistant import bootstrap, core, loader
from homeassistant.components import camera


async def run(tmp):
    Path(tmp, "custom_components").symlink_to(
        Path(__file__).resolve().parents[1] / "custom_components"
    )
    sys.path.insert(0, tmp)
    hass = core.HomeAssistant(tmp)
    hass.config.skip_pip = True
    loader.async_setup(hass)
    config = {
        "homeassistant": {
            "latitude": 0.0,
            "longitude": 0.0,
            "elevation": 0,
            "time_zone": "UTC",
            "unit_system": "metric",
            "country": "CN",
        },
        "http": {"server_host": "127.0.0.1", "server_port": 18173},
    }
    assert await bootstrap.async_from_config_dict(config, hass)
    await hass.async_start()
    try:
        from custom_components.ydkanjia import api

        demo = api.Camera(
            dict(
                mac_id="test",
                mac_name="Preview",
                baseUrl="https://demo.komect.com",
                jwtoken="fake",
            )
        )
        devices = [demo]
        if os.environ.get("TEST_REAL_CAMERA"):
            import json

            devices = await hass.async_add_executor_job(
                api.discover, json.loads(sys.stdin.readline())
            )
            assert len(devices) == 1
        with (
            patch.object(
                api,
                "new_qr",
                return_value=("id", "https://hsop.komect.com/?token=test", "test"),
            ),
            patch.object(
                api,
                "confirm",
                return_value={"phone": "demo", "device": "id", "token": "token"},
            ),
            patch.object(api, "discover", return_value=devices),
        ):
            flow = hass.config_entries.flow
            r = await flow.async_init("ydkanjia", context={"source": "user"})
            assert r["step_id"] == "scan"
            result = await flow.async_configure(r["flow_id"], {})
            assert result["type"] == "create_entry"
            entry = result["result"]
            await hass.async_block_till_done()
            print("State:", entry.state)
            assert len(hass.states.async_entity_ids("camera")) == 2
            assert len(hass.states.async_entity_ids("button")) == 4
            if not os.environ.get("TEST_REAL_CAMERA"):
                with patch.object(demo, "move") as move:
                    for key in hass.states.async_entity_ids("button"):
                        await hass.services.async_call(
                            "button", "press", {"entity_id": key}, blocking=True
                        )
                    assert sorted(c.args[0] for c in move.call_args_list) == [
                        1,
                        2,
                        3,
                        4,
                    ]
            if os.environ.get("TEST_REAL_CAMERA"):
                for entity_id in hass.states.async_entity_ids("camera"):
                    image = await camera.async_get_image(hass, entity_id)
                    assert image.content.startswith(b"\xff\xd8")
                    print("JPEG OK", len(image.content))
                    if hass.states.get(entity_id).attributes["supported_features"]:
                        assert (
                            await camera.async_get_stream_source(hass, entity_id)
                        ).startswith("https://")
                        ent = hass.data[camera.DATA_COMPONENT].get_entity(entity_id)
                        stream = await ent.async_create_stream()
                        output = stream.add_provider("hls")
                        await stream.start()
                        async with asyncio.timeout(24):
                            while not any(s.data_size for s in output.get_segments()):
                                await asyncio.sleep(0.2)
                        segment = next(s for s in output.get_segments() if s.data_size)
                        assert b"mp4a" in segment.init and (
                            b"hvc1" in segment.init
                            or b"hev1" in segment.init
                            or b"avc1" in segment.init
                        )
                        print("HLS video + audio OK", segment.data_size)
            assert await hass.config_entries.async_reload(entry.entry_id)
            assert await hass.config_entries.async_unload(entry.entry_id)
            assert all(
                s.state == "unavailable" for s in hass.states.async_all("camera")
            )
            print("PASS")
    finally:
        await hass.async_stop(force=True)


with tempfile.TemporaryDirectory() as tmp:
    asyncio.run(run(tmp))
