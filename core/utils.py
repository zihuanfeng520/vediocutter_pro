import os
import re
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional

VIDEO_EXTENSIONS = (
    ".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".wmv",
    ".m4v", ".mpg", ".mpeg", ".ts", ".m2ts", ".mts", ".3gp",
    ".ogv", ".vob", ".f4v", ".rmvb", ".asf", ".divx",
)

VIDEO_FILE_FILTER = (
    "影片檔案 (" + " ".join(f"*{ext}" for ext in VIDEO_EXTENSIONS) + ");;所有檔案 (*.*)"
)


def is_video_file(path: str) -> bool:
    return os.path.isfile(path) and path.lower().endswith(VIDEO_EXTENSIONS)


def scan_video_folder(folder_path: str) -> List[str]:
    """Return all video files in a folder (non-recursive)."""
    if not folder_path or not os.path.isdir(folder_path):
        return []
    files: List[str] = []
    try:
        for entry in os.scandir(folder_path):
            if entry.is_file() and entry.name.lower().endswith(VIDEO_EXTENSIONS):
                files.append(entry.path)
    except OSError:
        return []
    return files


def get_project_root() -> str:
    if hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS  # type: ignore[attr-defined]
    # core/utils.py -> project root is parent of core/
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_tool_path(filename: str) -> str:
    """Resolve bundled or system executable/resource path across platforms."""
    if os.name != "nt" and filename.lower().endswith(".exe"):
        filename = filename[:-4]

    root = get_project_root()
    local_path = os.path.join(root, filename)
    if os.path.exists(local_path):
        return local_path

    # Also check bin/ subfolder next to project
    bin_path = os.path.join(root, "bin", filename)
    if os.path.exists(bin_path):
        return bin_path

    system_path = shutil.which(filename)
    if system_path:
        return system_path

    return filename


def safe_subprocess_kwargs() -> Dict[str, Any]:
    """Return subprocess kwargs that suppress console windows on Windows."""
    if os.name == "nt":
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        return {
            "startupinfo": startupinfo,
            "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0),
        }
    return {}


def format_time(seconds: float, show_ms: bool = False) -> str:
    """Format seconds as HH:MM:SS or HH:MM:SS.mmm using integer milliseconds."""
    total_ms = max(0, int(round(seconds * 1000)))
    total_sec, ms = divmod(total_ms, 1000)
    hours, rem = divmod(total_sec, 3600)
    minutes, secs = divmod(rem, 60)
    if show_ms:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}"
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def format_duration_badge(seconds: float) -> str:
    """Compact YouTube-style duration badge: MM:SS or H:MM:SS."""
    total_sec = max(0, int(round(seconds)))
    hours, rem = divmod(total_sec, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def format_file_size(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "0 B"
    units = ("B", "KB", "MB", "GB", "TB")
    val = float(num_bytes)
    for unit in units:
        if val < 1024.0 or unit == units[-1]:
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{val:.1f} TB"


_TIMECODE_RE = re.compile(
    r"^\s*(?:(?:(\d+):)?(\d{1,2}):)?(\d+(?:\.\d+)?)\s*$"
)


def parse_timecode(text: str) -> Optional[float]:
    """Parse HH:MM:SS.mmm, MM:SS.mmm, or SS.mmm into seconds."""
    m = _TIMECODE_RE.match(text or "")
    if not m:
        return None
    h_str, m_str, s_str = m.groups()
    hours = int(h_str) if h_str is not None else 0
    minutes = int(m_str) if m_str is not None else 0
    seconds = float(s_str)
    return hours * 3600.0 + minutes * 60.0 + seconds


def unique_output_path(path: str, expected_ext: Optional[str] = None) -> str:
    """Ensure path has an extension and does not overwrite any existing file."""
    directory = os.path.dirname(path)
    filename = os.path.basename(path)
    stem, ext = os.path.splitext(filename)

    if not ext and expected_ext:
        ext = f".{expected_ext.lstrip('.')}"

    candidate = os.path.join(directory, f"{stem}{ext}") if directory else f"{stem}{ext}"
    counter = 1
    while os.path.exists(candidate):
        new_name = f"{stem}_{counter}{ext}"
        candidate = os.path.join(directory, new_name) if directory else new_name
        counter += 1
    return candidate


def build_default_cut_path(
    video_path: str,
    output_format: str,
    output_dir: Optional[str] = None,
    suffix: str = "cut",
) -> str:
    """Generate a non-duplicate default output file path."""
    target_dir = output_dir if (output_dir and os.path.isdir(output_dir)) else os.path.dirname(video_path)
    base_name = os.path.splitext(os.path.basename(video_path))[0]
    ext = output_format.lstrip(".")
    raw_path = os.path.join(target_dir, f"{base_name}_{suffix}.{ext}")
    return unique_output_path(raw_path, expected_ext=ext)
