from dataclasses import dataclass, field
from fractions import Fraction
import json
import os
import subprocess
from typing import Dict, List, Optional

from PyQt6.QtCore import QThread, pyqtSignal

from core.utils import get_tool_path, parse_timecode, safe_subprocess_kwargs


@dataclass
class AudioStreamInfo:
    index: int
    codec: str = ""
    channels: int = 0
    sample_rate: int = 0
    bitrate_kbps: float = 0.0
    language: str = ""
    title: str = ""


@dataclass
class VideoInfo:
    path: str
    duration: float = 0.0
    bitrate_kbps: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    video_codec: str = ""
    pix_fmt: str = ""
    is_hdr: bool = False
    hdr_format: str = "SDR"
    color_primaries: str = ""
    color_transfer: str = ""
    color_space: str = ""
    audio_streams: List[AudioStreamInfo] = field(default_factory=list)
    file_size_bytes: int = 0

    @property
    def has_audio(self) -> bool:
        return len(self.audio_streams) > 0

    @property
    def is_portrait(self) -> bool:
        return self.height > self.width > 0


def parse_frame_rate(rate_str: Optional[str]) -> float:
    """Safely parse FFprobe rational frame rate like '60000/1001' without eval()."""
    if not rate_str or rate_str in ("0/0", "N/A"):
        return 0.0
    try:
        if "/" in rate_str:
            num_s, den_s = rate_str.split("/", 1)
            den = int(den_s)
            if den == 0:
                return 0.0
            return float(Fraction(int(num_s), den))
        return float(rate_str)
    except (ValueError, ZeroDivisionError):
        return 0.0


def _extract_duration(fmt: Dict, streams: List[Dict]) -> float:
    for candidate in (fmt.get("duration"),):
        if candidate not in (None, "N/A", ""):
            try:
                val = float(candidate)
                if val > 0:
                    return val
            except ValueError:
                pass

    for s in streams:
        d = s.get("duration")
        if d not in (None, "N/A", ""):
            try:
                val = float(d)
                if val > 0:
                    return val
            except ValueError:
                pass
        tags = s.get("tags") or {}
        for k, v in tags.items():
            if k.upper() == "DURATION" and isinstance(v, str):
                parsed = parse_timecode(v)
                if parsed and parsed > 0:
                    return parsed
    return 0.0


def probe_video(video_path: str, timeout: float = 15.0) -> VideoInfo:
    """Run ffprobe and parse video/audio/HDR metadata safely."""
    ffprobe_path = get_tool_path("ffprobe.exe")
    cmd = [
        ffprobe_path,
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        video_path,
    ]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        **safe_subprocess_kwargs(),
    )
    if result.returncode != 0 or not result.stdout.strip():
        raise RuntimeError(result.stderr.strip() or "ffprobe 無法讀取此檔案")

    raw = json.loads(result.stdout)
    fmt = raw.get("format") or {}
    streams = raw.get("streams") or []

    file_size = 0
    try:
        file_size = int(fmt.get("size") or os.path.getsize(video_path))
    except (OSError, ValueError, TypeError):
        pass

    duration = _extract_duration(fmt, streams)

    bitrate_kbps = 0.0
    if fmt.get("bit_rate") not in (None, "N/A", ""):
        try:
            bitrate_kbps = int(fmt["bit_rate"]) / 1000.0
        except ValueError:
            pass
    if bitrate_kbps <= 0 and duration > 0 and file_size > 0:
        bitrate_kbps = (file_size * 8.0) / duration / 1000.0

    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    width = 0
    height = 0
    fps = 0.0
    video_codec = ""
    pix_fmt = ""
    color_primaries = ""
    color_transfer = ""
    color_space = ""
    is_hdr = False
    hdr_format = "SDR"

    if video_stream:
        width = int(video_stream.get("width") or 0)
        height = int(video_stream.get("height") or 0)
        # Prefer avg_frame_rate; fallback to r_frame_rate
        fps = parse_frame_rate(video_stream.get("avg_frame_rate"))
        if fps <= 0 or fps > 1000:
            fps = parse_frame_rate(video_stream.get("r_frame_rate"))
        video_codec = str(video_stream.get("codec_name") or "")
        pix_fmt = str(video_stream.get("pix_fmt") or "")
        color_primaries = str(video_stream.get("color_primaries") or "")
        color_transfer = str(video_stream.get("color_transfer") or "")
        color_space = str(video_stream.get("color_space") or "")

        if color_transfer == "smpte2084":
            is_hdr = True
            hdr_format = "HDR10 (PQ)"
        elif color_transfer == "arib-std-b67":
            is_hdr = True
            hdr_format = "HLG"
        elif color_primaries == "bt2020":
            is_hdr = True
            hdr_format = "HDR (BT.2020)"

    audio_streams: List[AudioStreamInfo] = []
    for s in streams:
        if s.get("codec_type") == "audio":
            tags = s.get("tags") or {}
            a_br = 0.0
            try:
                if s.get("bit_rate") not in (None, "N/A", ""):
                    a_br = int(s["bit_rate"]) / 1000.0
            except ValueError:
                pass
            audio_streams.append(
                AudioStreamInfo(
                    index=int(s.get("index", 0)),
                    codec=str(s.get("codec_name") or ""),
                    channels=int(s.get("channels") or 0),
                    sample_rate=int(s.get("sample_rate") or 0),
                    bitrate_kbps=a_br,
                    language=str(tags.get("language") or ""),
                    title=str(tags.get("title") or ""),
                )
            )

    return VideoInfo(
        path=video_path,
        duration=duration,
        bitrate_kbps=bitrate_kbps,
        width=width,
        height=height,
        fps=fps,
        video_codec=video_codec,
        pix_fmt=pix_fmt,
        is_hdr=is_hdr,
        hdr_format=hdr_format,
        color_primaries=color_primaries,
        color_transfer=color_transfer,
        color_space=color_space,
        audio_streams=audio_streams,
        file_size_bytes=file_size,
    )


class ProbeThread(QThread):
    """Non-blocking background video info probe."""

    finished = pyqtSignal(str, object)  # (video_path, VideoInfo)
    error = pyqtSignal(str, str)        # (video_path, error_msg)

    def __init__(self, video_path: str, parent=None):
        super().__init__(parent)
        self.video_path = video_path

    def run(self):
        try:
            info = probe_video(self.video_path)
            if not self.isInterruptionRequested():
                self.finished.emit(self.video_path, info)
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.error.emit(self.video_path, str(exc))
