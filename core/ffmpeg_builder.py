from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from core.probe import VideoInfo
from core.utils import get_tool_path


@dataclass
class CutSegment:
    start: float  # seconds
    end: float    # seconds

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


@dataclass
class ExportConfig:
    input_path: str
    output_path: str
    segments: List[CutSegment] = field(default_factory=list)
    mode: str = "copy"              # 'copy' or 'compress'
    quality: int = 23               # CRF / CQ (0..51)
    fps: Optional[int] = None
    bitrate_kbps: Optional[int] = None
    output_format: str = "mp4"
    resolution: str = "原始"        # '原始', '4K', '2K', '1080p', '720p'
    gpu_vendor: str = "CPU"         # 'CPU', 'NVIDIA', 'AMD', 'Intel'
    speed: float = 1.0              # 0.25 .. 4.0
    keep_hdr: bool = False
    keep_all_audio: bool = True
    merge_segments: bool = False    # True = concat into one file, False = separate clips
    video_info: Optional[VideoInfo] = None


_RES_LONG_EDGE = {
    "4K": 3840,
    "2K": 2560,
    "1080p": 1920,
    "720p": 1280,
}

_RES_SHORT_EDGE = {
    "4K": 2160,
    "2K": 1440,
    "1080p": 1080,
    "720p": 720,
}


def build_atempo_chain(speed: float) -> str:
    """Build valid chained FFmpeg atempo filters for speeds outside [0.5, 2.0]."""
    if abs(speed - 1.0) < 1e-4:
        return ""
    factors: List[float] = []
    remaining = max(0.125, min(8.0, float(speed)))
    while remaining > 2.0:
        factors.append(2.0)
        remaining /= 2.0
    while remaining < 0.5:
        factors.append(0.5)
        remaining /= 0.5
    factors.append(round(remaining, 4))
    return ",".join(f"atempo={f:g}" for f in factors)


def build_scale_filter(
    res_label: str,
    video_info: Optional[VideoInfo] = None,
    use_cuda_scale: bool = False,
) -> Optional[str]:
    """
    Build an even-dimension-safe scale filter (-2 instead of -1) that handles
    both landscape and portrait videos sensibly without crashing 4:2:0 encoders.
    """
    if not res_label or "原始" in res_label:
        return None

    key = next((k for k in _RES_LONG_EDGE if k in res_label), None)
    if not key:
        return None

    long_edge = _RES_LONG_EDGE[key]
    is_portrait = bool(video_info and video_info.is_portrait)

    # Landscape 1080p -> 1920:-2 ; Portrait 1080p -> -2:1920 (so 1080x1920 stays 1080x1920!)
    dims = f"-2:{long_edge}" if is_portrait else f"{long_edge}:-2"
    if use_cuda_scale:
        return f"scale_cuda={dims}"
    return f"scale={dims}"


def check_copy_compatibility_warning(
    video_info: Optional[VideoInfo], output_format: str
) -> Optional[str]:
    """Return a human-readable warning if stream-copying into container may fail."""
    if not video_info:
        return None
    fmt = output_format.lower().lstrip(".")
    vcodec = video_info.video_codec.lower()
    acodecs = {a.codec.lower() for a in video_info.audio_streams}

    if fmt == "mp4":
        if vcodec in ("vp8", "vp9", "theora", "wmv3", "wmv2"):
            return f"來源影片視訊編碼 ({vcodec}) 可能不相容 MP4 無損封裝，建議改選 MKV 或使用進階模式轉檔。"
        if any(a in ("vorbis", "pcm_s16le", "pcm_s24le", "wmav2") for a in acodecs):
            return f"來源音訊編碼 ({', '.join(acodecs)}) 可能不相容 MP4 無損封裝，建議改選 MKV 或使用進階模式。"
    elif fmt == "avi":
        if vcodec in ("hevc", "av1", "vp9"):
            return f"AVI 容器不適合無損封裝 {vcodec.upper()}，建議改用 MP4 或 MKV。"
    return None


def build_ffmpeg_command(
    config: ExportConfig,
    segment: CutSegment,
    output_path: str,
    use_hw_decode: bool = True,
    use_cuda_scale: bool = True,
    ffmpeg_path: Optional[str] = None,
) -> List[str]:
    """Build a complete, safe FFmpeg CLI command for a single segment."""
    exe = ffmpeg_path or get_tool_path("ffmpeg.exe")
    cmd: List[str] = [exe, "-hide_banner", "-v", "warning"]
    duration = segment.duration
    vinfo = config.video_info
    has_audio = True if vinfo is None else vinfo.has_audio
    fmt = config.output_format.lower().lstrip(".")

    if config.mode == "copy":
        # Never attach -hwaccel in stream-copy mode
        cmd.extend(["-ss", f"{segment.start:.3f}"])
        cmd.extend(["-i", config.input_path])
        cmd.extend(["-t", f"{duration:.3f}"])
        cmd.extend(["-map", "0:v:0"])
        if has_audio:
            cmd.extend(["-map", "0:a?" if config.keep_all_audio else "0:a:0?"])
        cmd.extend(["-c", "copy", "-avoid_negative_ts", "make_zero"])
        if fmt in ("mp4", "mov"):
            cmd.extend(["-movflags", "+faststart"])
        cmd.extend(["-progress", "pipe:1", "-nostats", "-y", output_path])
        return cmd

    # --- Compress / Re-encode mode ---
    vendor = config.gpu_vendor
    speed_changed = abs(config.speed - 1.0) > 1e-4
    scale_requested = bool(config.resolution and "原始" not in config.resolution)

    # Zero-copy CUDA scaling is safe when NVIDIA + scaling + no CPU setpts + SDR (or compatible 10-bit)
    enable_cuda_zero_copy = (
        use_hw_decode
        and use_cuda_scale
        and vendor == "NVIDIA"
        and scale_requested
        and not speed_changed
        and not config.keep_hdr
    )

    if use_hw_decode:
        if vendor == "NVIDIA":
            cmd.extend(["-hwaccel", "cuda"])
            if enable_cuda_zero_copy:
                cmd.extend(["-hwaccel_output_format", "cuda"])
        elif vendor == "Intel":
            cmd.extend(["-hwaccel", "qsv"])
        elif vendor == "AMD":
            cmd.extend(["-hwaccel", "d3d11va"])

    cmd.extend(["-ss", f"{segment.start:.3f}"])
    cmd.extend(["-i", config.input_path])
    cmd.extend(["-t", f"{duration:.3f}"])

    # Explicit stream mapping (preserve multi-track audio cleanly without breaking on data streams)
    cmd.extend(["-map", "0:v:0"])
    if has_audio:
        cmd.extend(["-map", "0:a?" if config.keep_all_audio else "0:a:0?"])

    q = config.quality
    b = config.bitrate_kbps

    if config.keep_hdr:
        # 10-bit HEVC HDR
        if vendor == "NVIDIA":
            cmd.extend(["-c:v", "hevc_nvenc", "-preset", "p4", "-profile:v", "main10", "-pix_fmt", "p010le"])
            if not b:
                cmd.extend(["-rc", "constqp", "-qp", "0"] if q == 0 else ["-rc", "vbr", "-cq", str(q), "-b:v", "0"])
        elif vendor == "AMD":
            cmd.extend(["-c:v", "hevc_amf", "-usage", "transcoding", "-profile:v", "main10", "-pix_fmt", "p010le"])
            if not b:
                amf_q = max(1, q)
                cmd.extend(["-rc", "cqp", "-qp_i", str(amf_q), "-qp_p", str(amf_q)])
        elif vendor == "Intel":
            cmd.extend(["-c:v", "hevc_qsv", "-preset", "medium", "-profile:v", "main10", "-pix_fmt", "p010le"])
            if not b:
                cmd.extend(["-global_quality", str(max(1, q))])
        else:
            cmd.extend(["-c:v", "libx265", "-preset", "medium", "-pix_fmt", "yuv420p10le"])
            if not b:
                if q == 0:
                    cmd.extend(["-x265-params", "lossless=1"])
                else:
                    cmd.extend(["-crf", str(q)])

        # Preserve actual source HDR transfer (PQ vs HLG) rather than blindly forcing PQ
        trc = "arib-std-b67" if (vinfo and vinfo.color_transfer == "arib-std-b67") else "smpte2084"
        cmd.extend([
            "-color_primaries", "bt2020",
            "-color_trc", trc,
            "-colorspace", "bt2020nc",
        ])
    else:
        # 8-bit SDR H.264
        if vendor == "NVIDIA":
            cmd.extend(["-c:v", "h264_nvenc", "-preset", "p4"])
            if not enable_cuda_zero_copy:
                cmd.extend(["-pix_fmt", "yuv420p"])
            if not b:
                cmd.extend(["-rc", "constqp", "-qp", "0"] if q == 0 else ["-rc", "vbr", "-cq", str(q), "-b:v", "0"])
        elif vendor == "AMD":
            cmd.extend(["-c:v", "h264_amf", "-usage", "transcoding", "-pix_fmt", "yuv420p"])
            if not b:
                amf_q = max(1, q)
                cmd.extend(["-rc", "cqp", "-qp_i", str(amf_q), "-qp_p", str(amf_q)])
        elif vendor == "Intel":
            cmd.extend(["-c:v", "h264_qsv", "-preset", "medium", "-pix_fmt", "yuv420p"])
            if not b:
                cmd.extend(["-global_quality", str(max(1, q))])
        else:
            cmd.extend(["-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p"])
            if not b:
                cmd.extend(["-crf", str(q)])

    # Explicit bitrate target (VBR with sensible 1.5x peak headroom)
    if b:
        if vendor == "NVIDIA":
            cmd.extend(["-rc", "vbr"])
        elif vendor == "AMD":
            cmd.extend(["-rc", "vbr_peak"])
        cmd.extend(["-b:v", f"{b}k", "-maxrate", f"{int(b * 1.5)}k", "-bufsize", f"{b * 2}k"])

    # Video filters
    vfilters: List[str] = []
    scale_f = build_scale_filter(config.resolution, vinfo, use_cuda_scale=enable_cuda_zero_copy)
    if scale_f:
        vfilters.append(scale_f)
    if speed_changed:
        vfilters.append(f"setpts={1.0 / config.speed:.6f}*PTS")
    if vfilters:
        cmd.extend(["-vf", ",".join(vfilters)])

    # Audio handling
    if has_audio:
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])
        if speed_changed:
            atempo = build_atempo_chain(config.speed)
            if atempo:
                cmd.extend(["-af", atempo])
    else:
        cmd.extend(["-an"])

    if config.fps:
        cmd.extend(["-r", str(config.fps)])

    if fmt in ("mp4", "mov"):
        cmd.extend(["-movflags", "+faststart"])

    cmd.extend(["-progress", "pipe:1", "-nostats", "-y", output_path])
    return cmd


def estimate_file_size_mb(
    video_info: Optional[VideoInfo],
    total_cut_duration: float,
    mode: str,
    quality: int = 23,
    bitrate_kbps: Optional[int] = None,
    resolution: str = "原始",
    speed: float = 1.0,
    keep_hdr: bool = False,
    keep_all_audio: bool = True,
) -> Tuple[float, str]:
    """
    Estimate output file size in MB with physically sensible bitrate math:
    - Manual bitrate cap is NOT wrongly downscaled by resolution factor
    - CRF scales logarithmically (~2x per 6 CRF steps)
    - Accounts for audio tracks, resolution pixel ratio vs source, and HEVC efficiency
    """
    if not video_info or total_cut_duration <= 0:
        return 0.0, ""

    eff_speed = speed if mode == "compress" else 1.0
    out_duration = max(0.0, total_cut_duration / max(0.1, eff_speed))
    if out_duration <= 0:
        return 0.0, ""

    src_br = video_info.bitrate_kbps
    if src_br <= 0:
        return 0.0, ""

    if mode == "copy":
        size_mb = (src_br * out_duration) / 8.0 / 1024.0
        return size_mb, "無損"

    # Audio bitrate contribution
    if video_info.has_audio:
        track_count = len(video_info.audio_streams) if keep_all_audio else 1
        audio_kbps = 192.0 * max(1, track_count)
    else:
        audio_kbps = 0.0

    if bitrate_kbps is not None and bitrate_kbps > 0:
        # User explicitly set target video bitrate -> do NOT scale it by resolution!
        video_kbps = float(bitrate_kbps)
    else:
        # Baseline video bitrate excluding approximate source audio
        src_video_kbps = max(200.0, src_br - audio_kbps)
        # Logarithmic CRF model centered around CRF 23 (~0.65x of high-bitrate game capture)
        crf_factor = 0.65 * (2.0 ** ((23 - quality) / 6.0))
        crf_factor = max(0.08, min(3.5, crf_factor))
        video_kbps = src_video_kbps * crf_factor

        # Resolution pixel ratio relative to actual source resolution
        res_key = next((k for k in _RES_LONG_EDGE if k in resolution), None)
        if res_key and video_info.width > 0 and video_info.height > 0:
            src_pixels = video_info.width * video_info.height
            tgt_pixels = _RES_LONG_EDGE[res_key] * _RES_SHORT_EDGE[res_key]
            pixel_ratio = min(1.5, max(0.15, (tgt_pixels / src_pixels) ** 0.75))
            video_kbps *= pixel_ratio

        # HEVC is ~30% more efficient than H.264 at similar perceptual quality
        if keep_hdr:
            video_kbps *= 0.72

    total_kbps = video_kbps + audio_kbps
    size_mb = (total_kbps * out_duration) / 8.0 / 1024.0
    tag = "HDR 壓縮" if keep_hdr else "壓縮"
    return size_mb, tag
