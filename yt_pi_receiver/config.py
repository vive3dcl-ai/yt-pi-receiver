from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    import tomli as tomllib  # type: ignore


DEFAULT_CONFIG_PATHS = (
    Path("/etc/yt-pi-receiver/config.toml"),
    Path.home() / ".config" / "yt-pi-receiver" / "config.toml",
    Path(__file__).resolve().parent.parent / "config.example.toml",
)


@dataclass
class Config:
    host: str = "0.0.0.0"
    port: int = 9870
    token: str = ""
    alsa_device: str = "default"
    framebuffer: str = "/dev/fb0"
    sdl_videodriver: str = "fbcon"
    ui_width: int = 480
    ui_height: int = 320
    audio_buffer_ms: int = 80
    mute_local_default: bool = True


def generate_token() -> str:
    return secrets.token_urlsafe(24)


def load_config(path: Path | None = None) -> Config:
    cfg = Config()
    config_path = path
    if config_path is None:
        for candidate in DEFAULT_CONFIG_PATHS:
            if candidate.is_file():
                config_path = candidate
                break

    if config_path and config_path.is_file():
        with config_path.open("rb") as fh:
            data = tomllib.load(fh)
        bridge = data.get("bridge", {})
        audio = data.get("audio", {})
        ui = data.get("ui", {})
        cfg.host = str(bridge.get("host", cfg.host))
        cfg.port = int(bridge.get("port", cfg.port))
        cfg.token = str(bridge.get("token", cfg.token))
        cfg.alsa_device = str(audio.get("device", cfg.alsa_device))
        cfg.audio_buffer_ms = int(audio.get("buffer_ms", cfg.audio_buffer_ms))
        cfg.framebuffer = str(ui.get("framebuffer", cfg.framebuffer))
        cfg.sdl_videodriver = str(ui.get("sdl_videodriver", cfg.sdl_videodriver))
        cfg.ui_width = int(ui.get("width", cfg.ui_width))
        cfg.ui_height = int(ui.get("height", cfg.ui_height))

    if not cfg.token:
        cfg.token = os.environ.get("YT_PI_TOKEN", "") or generate_token()

    return cfg
