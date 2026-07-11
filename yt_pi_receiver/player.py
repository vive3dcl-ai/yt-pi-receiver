from __future__ import annotations

import logging
import queue
import threading
from typing import Optional

from .yt_pi_protocol import OPUS_CHANNELS, OPUS_FRAME_SAMPLES, OPUS_SAMPLE_RATE

log = logging.getLogger(__name__)


class AudioPlayer:
    """Decode Opus frames and play PCM via sounddevice (ALSA/Pulse)."""

    def __init__(self, device: str = "default", buffer_ms: int = 80) -> None:
        self.device = device
        self.buffer_ms = buffer_ms
        self._pcm_queue: queue.Queue[bytes] = queue.Queue(maxsize=64)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._decoder = None
        self._stream = None
        self.last_timestamp_ms = 0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        try:
            import opuslib  # type: ignore

            self._decoder = opuslib.Decoder(OPUS_SAMPLE_RATE, OPUS_CHANNELS)
        except Exception as exc:  # noqa: BLE001
            log.warning("opuslib unavailable (%s); audio decode disabled", exc)
            self._decoder = None
            return

        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="audio-player", daemon=True)
        self._thread.start()
        log.info("Audio player started (device=%s)", self.device)

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
            self._thread = None
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:  # noqa: BLE001
                pass
            self._stream = None

    def push_opus(self, packet: bytes, timestamp_ms: int) -> None:
        self.last_timestamp_ms = timestamp_ms
        if self._decoder is None:
            return
        try:
            pcm = self._decoder.decode(packet, OPUS_FRAME_SAMPLES)
        except Exception as exc:  # noqa: BLE001
            log.debug("Opus decode failed: %s", exc)
            return
        try:
            self._pcm_queue.put_nowait(pcm)
        except queue.Full:
            try:
                self._pcm_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self._pcm_queue.put_nowait(pcm)
            except queue.Full:
                pass

    def _run(self) -> None:
        try:
            import sounddevice as sd
        except Exception as exc:  # noqa: BLE001
            log.error("sounddevice unavailable: %s", exc)
            return

        blocksize = OPUS_FRAME_SAMPLES
        try:
            self._stream = sd.RawOutputStream(
                samplerate=OPUS_SAMPLE_RATE,
                channels=OPUS_CHANNELS,
                dtype="int16",
                blocksize=blocksize,
                device=self.device if self.device != "default" else None,
            )
            self._stream.start()
        except Exception as exc:  # noqa: BLE001
            log.error("Failed to open audio device %s: %s", self.device, exc)
            return

        silence = (b"\x00\x00" * OPUS_CHANNELS) * blocksize
        while not self._stop.is_set():
            try:
                pcm = self._pcm_queue.get(timeout=0.05)
            except queue.Empty:
                pcm = silence
            try:
                self._stream.write(pcm)
            except Exception as exc:  # noqa: BLE001
                log.debug("Audio write error: %s", exc)
