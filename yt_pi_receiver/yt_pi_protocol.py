"""Shared protocol constants for YTMDesktop ↔ yt-pi-receiver.

Keep in sync with protocol/ts/index.ts and protocol/PROTOCOL.md
"""

from __future__ import annotations

import struct
from typing import Optional, Tuple

PROTOCOL_VERSION = 1
DEFAULT_PORT = 9870
WS_PATH = "/bridge"

OPUS_SAMPLE_RATE = 48000
OPUS_CHANNELS = 2
OPUS_FRAME_MS = 20
OPUS_FRAME_SAMPLES = (OPUS_SAMPLE_RATE * OPUS_FRAME_MS) // 1000  # 960

# Little-endian uint32 for ASCII bytes Y T P I
AUDIO_MAGIC = 0x49505459
AUDIO_HEADER_SIZE = 16
AUDIO_HEADER_STRUCT = struct.Struct("<IIII")


def build_audio_frame(seq: int, timestamp_ms: int, opus_packet: bytes) -> bytes:
    header = AUDIO_HEADER_STRUCT.pack(AUDIO_MAGIC, seq & 0xFFFFFFFF, timestamp_ms & 0xFFFFFFFF, len(opus_packet))
    return header + opus_packet


def parse_audio_frame(data: bytes) -> Optional[Tuple[int, int, bytes]]:
    if len(data) < AUDIO_HEADER_SIZE:
        return None
    magic, seq, timestamp_ms, payload_length = AUDIO_HEADER_STRUCT.unpack_from(data, 0)
    if magic != AUDIO_MAGIC:
        return None
    if len(data) < AUDIO_HEADER_SIZE + payload_length:
        return None
    return seq, timestamp_ms, data[AUDIO_HEADER_SIZE : AUDIO_HEADER_SIZE + payload_length]
