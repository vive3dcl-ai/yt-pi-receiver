from __future__ import annotations

import io
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Optional
from urllib.request import urlopen

log = logging.getLogger(__name__)


@dataclass
class NowPlaying:
    title: str = "Waiting for YTMDesktop…"
    artist: str = ""
    album: str = ""
    cover_url: Optional[str] = None
    cover_base64: Optional[str] = None
    position_ms: int = 0
    duration_ms: int = 0
    playing: bool = False
    video_id: str = ""
    updated_at: float = field(default_factory=time.time)


class NowPlayingUI:
    """Fullscreen now-playing UI via pygame (framebuffer / X11 / dummy)."""

    def __init__(self, width: int = 480, height: int = 320, framebuffer: str = "/dev/fb0", sdl_videodriver: str = "fbcon") -> None:
        self.width = width
        self.height = height
        self.framebuffer = framebuffer
        self.sdl_videodriver = sdl_videodriver
        self.state = NowPlaying()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._cover_surface = None
        self._cover_key: Optional[str] = None

    def update(self, **kwargs) -> None:
        with self._lock:
            for key, value in kwargs.items():
                if hasattr(self.state, key):
                    setattr(self.state, key, value)
            self.state.updated_at = time.time()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="now-playing-ui", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
            self._thread = None

    def _run(self) -> None:
        import os

        # Prefer real display; fall back to dummy for headless smoke tests.
        if self.sdl_videodriver and not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
            os.environ.setdefault("SDL_VIDEODRIVER", self.sdl_videodriver)
            os.environ.setdefault("SDL_FBDEV", self.framebuffer)

        try:
            import pygame
        except Exception as exc:  # noqa: BLE001
            log.error("pygame unavailable: %s", exc)
            self._idle_loop()
            return

        try:
            pygame.init()
            screen = pygame.display.set_mode((self.width, self.height))
            pygame.display.set_caption("yt-pi-receiver")
            clock = pygame.time.Clock()
            font_title = pygame.font.SysFont("DejaVu Sans", 28, bold=True)
            font_artist = pygame.font.SysFont("DejaVu Sans", 20)
            font_meta = pygame.font.SysFont("DejaVu Sans", 14)
        except Exception as exc:  # noqa: BLE001
            log.warning("Display init failed (%s); running headless UI loop", exc)
            self._idle_loop()
            return

        bg = (18, 18, 22)
        accent = (226, 70, 70)
        text_primary = (245, 245, 245)
        text_secondary = (180, 180, 190)
        bar_bg = (50, 50, 58)

        while not self._stop.is_set():
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self._stop.set()

            with self._lock:
                state = NowPlaying(**self.state.__dict__)

            # Advance seekbar locally while playing between state updates.
            if state.playing and state.duration_ms > 0:
                elapsed = (time.time() - state.updated_at) * 1000
                position = min(state.duration_ms, state.position_ms + int(elapsed))
            else:
                position = state.position_ms

            screen.fill(bg)

            cover_size = min(self.height - 80, self.width // 3)
            cover_x = 24
            cover_y = (self.height - cover_size) // 2 - 10
            self._ensure_cover(pygame, state, cover_size)
            if self._cover_surface is not None:
                screen.blit(self._cover_surface, (cover_x, cover_y))
            else:
                pygame.draw.rect(screen, (40, 40, 48), (cover_x, cover_y, cover_size, cover_size), border_radius=8)

            text_x = cover_x + cover_size + 24
            text_w = self.width - text_x - 24

            title_surf = font_title.render(self._ellipsize(state.title, 36), True, text_primary)
            artist_surf = font_artist.render(self._ellipsize(state.artist, 40), True, text_secondary)
            screen.blit(title_surf, (text_x, cover_y + 8))
            screen.blit(artist_surf, (text_x, cover_y + 48))

            if state.album:
                album_surf = font_meta.render(self._ellipsize(state.album, 42), True, text_secondary)
                screen.blit(album_surf, (text_x, cover_y + 78))

            status = "▶ Playing" if state.playing else "⏸ Paused"
            status_surf = font_meta.render(status, True, accent if state.playing else text_secondary)
            screen.blit(status_surf, (text_x, cover_y + 110))

            bar_y = self.height - 48
            bar_x = 24
            bar_w = self.width - 48
            pygame.draw.rect(screen, bar_bg, (bar_x, bar_y, bar_w, 8), border_radius=4)
            if state.duration_ms > 0:
                frac = max(0.0, min(1.0, position / state.duration_ms))
                pygame.draw.rect(screen, accent, (bar_x, bar_y, int(bar_w * frac), 8), border_radius=4)

            time_text = f"{self._fmt_ms(position)} / {self._fmt_ms(state.duration_ms)}"
            time_surf = font_meta.render(time_text, True, text_secondary)
            screen.blit(time_surf, (bar_x, bar_y + 14))

            pygame.display.flip()
            clock.tick(30)

        pygame.quit()

    def _idle_loop(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                state = self.state
            log.info(
                "UI[headless] %s — %s | %s/%s playing=%s",
                state.title,
                state.artist,
                self._fmt_ms(state.position_ms),
                self._fmt_ms(state.duration_ms),
                state.playing,
            )
            self._stop.wait(2.0)

    def _ensure_cover(self, pygame, state: NowPlaying, size: int) -> None:
        key = state.cover_base64 or state.cover_url
        if not key or key == self._cover_key:
            return
        try:
            if state.cover_base64:
                import base64

                raw = base64.b64decode(state.cover_base64)
            elif state.cover_url:
                with urlopen(state.cover_url, timeout=5) as resp:  # noqa: S310
                    raw = resp.read()
            else:
                return
            image = pygame.image.load(io.BytesIO(raw))
            self._cover_surface = pygame.transform.smoothscale(image, (size, size))
            self._cover_key = key
        except Exception as exc:  # noqa: BLE001
            log.debug("Cover load failed: %s", exc)

    @staticmethod
    def _fmt_ms(ms: int) -> str:
        total = max(0, ms // 1000)
        m, s = divmod(total, 60)
        return f"{m}:{s:02d}"

    @staticmethod
    def _ellipsize(text: str, limit: int) -> str:
        if len(text) <= limit:
            return text
        return text[: max(0, limit - 1)] + "…"
