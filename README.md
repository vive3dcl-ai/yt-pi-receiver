# yt-pi-receiver

Receives player metadata and Opus audio from the YTMDesktop fork over WebSocket,
plays audio on the Raspberry Pi, and shows a now-playing UI on the GPIO / framebuffer display.

## Install on the Raspberry Pi

```bash
git clone https://github.com/vive3dcl-ai/yt-pi-receiver.git
cd yt-pi-receiver
sudo ./install.sh
```

The installer prints an **auth token**. Copy it into YTMDesktop → Integrations → Raspberry Pi bridge, set the Pi IP, and enable the bridge.

```bash
# Check service
sudo systemctl status yt-pi-receiver
curl http://127.0.0.1:9870/health
```

## Manual run (dev)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
python -m yt_pi_receiver --config config.example.toml -v
```

## Config

Installed path: `/etc/yt-pi-receiver/config.toml`  
Example: [`config.example.toml`](config.example.toml)

| Section | Keys |
|---------|------|
| `[bridge]` | `host`, `port` (9870), `token` |
| `[audio]` | `device` (ALSA/Pulse), `buffer_ms` |
| `[ui]` | `framebuffer`, `sdl_videodriver`, `width`, `height` |

## Protocol

WebSocket `ws://<pi-ip>:9870/bridge` — see comments in `yt_pi_receiver/yt_pi_protocol.py`.
