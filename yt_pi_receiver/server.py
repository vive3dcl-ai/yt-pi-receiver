from __future__ import annotations

import json
import logging
from typing import Optional

from aiohttp import WSMsgType, web

from .yt_pi_protocol import PROTOCOL_VERSION, parse_audio_frame

from .config import Config
from .player import AudioPlayer
from .ui import NowPlayingUI

log = logging.getLogger(__name__)


class BridgeServer:
    def __init__(self, config: Config, player: AudioPlayer, ui: NowPlayingUI) -> None:
        self.config = config
        self.player = player
        self.ui = ui
        self._active: Optional[web.WebSocketResponse] = None
        self.app = web.Application()
        self.app.router.add_get("/bridge", self.handle_bridge)
        self.app.router.add_get("/health", self.handle_health)

    async def handle_health(self, _request: web.Request) -> web.Response:
        return web.json_response(
            {
                "ok": True,
                "connected": self._active is not None and not self._active.closed,
                "title": self.ui.state.title,
                "artist": self.ui.state.artist,
                "playing": self.ui.state.playing,
                "position_ms": self.ui.state.position_ms,
                "duration_ms": self.ui.state.duration_ms,
                "last_audio_ts_ms": self.player.last_timestamp_ms,
            }
        )

    async def handle_bridge(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        authenticated = False

        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        payload = json.loads(msg.data)
                    except json.JSONDecodeError:
                        await ws.send_json({"type": "hello_fail", "reason": "invalid_json"})
                        break

                    msg_type = payload.get("type")
                    if not authenticated:
                        if msg_type != "hello":
                            await ws.send_json({"type": "hello_fail", "reason": "expected_hello"})
                            break
                        token = str(payload.get("token", ""))
                        if token != self.config.token:
                            await ws.send_json({"type": "hello_fail", "reason": "invalid_token"})
                            break
                        authenticated = True
                        if self._active and self._active is not ws and not self._active.closed:
                            await self._active.close()
                        self._active = ws
                        await ws.send_json(
                            {
                                "type": "hello_ok",
                                "version": PROTOCOL_VERSION,
                                "server": "yt-pi-receiver",
                            }
                        )
                        log.info("Client authenticated: %s", payload.get("client"))
                        continue

                    if msg_type == "state":
                        self.ui.update(
                            title=str(payload.get("title") or "Unknown"),
                            artist=str(payload.get("artist") or ""),
                            album=str(payload.get("album") or ""),
                            cover_url=payload.get("coverUrl"),
                            cover_base64=payload.get("coverBase64"),
                            position_ms=int(payload.get("positionMs") or 0),
                            duration_ms=int(payload.get("durationMs") or 0),
                            playing=bool(payload.get("playing")),
                            video_id=str(payload.get("videoId") or ""),
                        )
                    elif msg_type == "ping":
                        await ws.send_json({"type": "pong", "ts": payload.get("ts", 0)})

                elif msg.type == WSMsgType.BINARY:
                    if not authenticated:
                        break
                    parsed = parse_audio_frame(msg.data)
                    if parsed is None:
                        continue
                    _seq, timestamp_ms, opus_packet = parsed
                    self.player.push_opus(opus_packet, timestamp_ms)

                elif msg.type in (WSMsgType.CLOSE, WSMsgType.ERROR):
                    break
        finally:
            if self._active is ws:
                self._active = None
                self.ui.update(playing=False)
            log.info("Client disconnected")

        return ws


async def start_app(config: Config) -> web.AppRunner:
    player = AudioPlayer(device=config.alsa_device, buffer_ms=config.audio_buffer_ms)
    ui = NowPlayingUI(
        width=config.ui_width,
        height=config.ui_height,
        framebuffer=config.framebuffer,
        sdl_videodriver=config.sdl_videodriver,
    )
    player.start()
    ui.start()

    bridge = BridgeServer(config, player, ui)
    runner = web.AppRunner(bridge.app)
    await runner.setup()
    site = web.TCPSite(runner, config.host, config.port)
    await site.start()
    log.info("Listening on ws://%s:%s/bridge", config.host, config.port)
    log.info("Auth token: %s", config.token)
    return runner
