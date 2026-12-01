import subprocess
from typing import Optional, Tuple

from PyQt6.QtCore import QObject, QRunnable, pyqtSignal
from PyQt6.QtGui import QImage

from core.utils import get_tool_path, safe_subprocess_kwargs


class ThumbnailSignals(QObject):
    ready = pyqtSignal(str, QImage, float)  # (video_path, thumbnail_image, duration_sec)


def extract_thumbnail_and_duration(video_path: str, thumb_width: int = 240) -> Tuple[QImage, float]:
    """Quickly extract a 16:9 thumbnail (JPEG via stdout) and duration via ffprobe."""
    duration = 0.0
    ffprobe_path = get_tool_path("ffprobe.exe")
    try:
        res = subprocess.run(
            [
                ffprobe_path,
                "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                video_path,
            ],
            capture_output=True,
            text=True,
            timeout=5,
            **safe_subprocess_kwargs(),
        )
        if res.returncode == 0 and res.stdout.strip():
            duration = max(0.0, float(res.stdout.strip().splitlines()[0]))
    except Exception:
        pass

    seek_sec = min(1.0, duration * 0.1) if duration > 0.2 else 0.0
    ffmpeg_path = get_tool_path("ffmpeg.exe")
    img = QImage()
    for ss in (seek_sec, 0.0):
        try:
            cmd = [
                ffmpeg_path,
                "-hide_banner",
                "-v", "error",
                "-ss", f"{ss:.2f}",
                "-i", video_path,
                "-frames:v", "1",
                "-vf", f"scale={thumb_width}:-2",
                "-f", "image2pipe",
                "-vcodec", "mjpeg",
                "-q:v", "5",
                "pipe:1",
            ]
            proc = subprocess.run(
                cmd,
                capture_output=True,
                timeout=8,
                **safe_subprocess_kwargs(),
            )
            if proc.returncode == 0 and proc.stdout:
                loaded = QImage.fromData(proc.stdout, "JPG")
                if not loaded.isNull():
                    img = loaded
                    break
        except Exception:
            continue
    return img, duration


def extract_first_frame(video_path: str, max_width: int = 1280) -> QImage:
    """Fast, deterministic extraction of exact frame 0 for instant preview on load."""
    ffmpeg_path = get_tool_path("ffmpeg.exe")
    try:
        cmd = [
            ffmpeg_path,
            "-hide_banner",
            "-v", "error",
            "-i", video_path,
            "-frames:v", "1",
            "-vf", f"scale='min({max_width},iw)':-2",
            "-f", "image2pipe",
            "-vcodec", "mjpeg",
            "-q:v", "3",
            "pipe:1",
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            timeout=6,
            **safe_subprocess_kwargs(),
        )
        if proc.returncode == 0 and proc.stdout:
            img = QImage.fromData(proc.stdout, "JPG")
            if not img.isNull():
                return img
    except Exception:
        pass
    return QImage()


class ThumbnailTask(QRunnable):
    def __init__(self, video_path: str, generation_id: int, signals: ThumbnailSignals, cancel_check):
        super().__init__()
        self.video_path = video_path
        self.generation_id = generation_id
        self.signals = signals
        self.cancel_check = cancel_check

    def run(self):
        if self.cancel_check(self.generation_id):
            return
        img, duration = extract_thumbnail_and_duration(self.video_path)
        if self.cancel_check(self.generation_id):
            return
        self.signals.ready.emit(self.video_path, img, duration)
