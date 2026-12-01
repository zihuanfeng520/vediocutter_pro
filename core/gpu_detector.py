from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import os
import shutil
import subprocess
from typing import List, Tuple

from PyQt6.QtCore import QThread, pyqtSignal

from core.utils import get_tool_path, safe_subprocess_kwargs


@dataclass
class GPUCheckResult:
    report: str
    recommended_vendor: str = "CPU"
    gpu_names: List[str] = field(default_factory=list)
    h264_vendors: List[str] = field(default_factory=list)
    hevc10_vendors: List[str] = field(default_factory=list)
    ffmpeg_found: bool = True


def _detect_gpu_names_windows_registry() -> List[str]:
    """Read display adapter names from Windows registry (~2ms vs PowerShell 1.5s)."""
    names: List[str] = []
    if os.name != "nt":
        return names
    try:
        import winreg

        base_key_path = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_key_path) as base_key:
            idx = 0
            while True:
                try:
                    sub_name = winreg.EnumKey(base_key, idx)
                    idx += 1
                except OSError:
                    break
                if not sub_name.isdigit():
                    continue
                try:
                    with winreg.OpenKey(base_key, sub_name) as sub_key:
                        desc, _ = winreg.QueryValueEx(sub_key, "DriverDesc")
                        if desc and desc not in names:
                            names.append(str(desc))
                except OSError:
                    continue
    except Exception:
        pass
    return names


def _detect_gpu_names_powershell() -> List[str]:
    if os.name != "nt":
        return []
    try:
        ps_cmd = "Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name"
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=6,
            **safe_subprocess_kwargs(),
        )
        if res.returncode == 0:
            return [line.strip() for line in res.stdout.splitlines() if line.strip()]
    except Exception:
        pass
    return []


def detect_gpu_names() -> List[str]:
    names = _detect_gpu_names_windows_registry()
    if names:
        return names
    return _detect_gpu_names_powershell()


def _test_encoder(
    ffmpeg_path: str, vendor: str, encoder: str, is_hevc10: bool
) -> Tuple[str, bool, bool, str]:
    """Encode 1 tiny 256x256 frame to quickly verify hardware encoder availability."""
    cmd = [
        ffmpeg_path,
        "-y",
        "-v", "error",
        "-f", "lavfi",
        "-i", "color=s=256x256:d=0.1",
        "-frames:v", "1",
        "-c:v", encoder,
    ]
    if is_hevc10:
        cmd.extend(["-profile:v", "main10", "-pix_fmt", "p010le"])
    else:
        cmd.extend(["-pix_fmt", "yuv420p"])
    cmd.extend(["-f", "null", "-"])

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6,
            **safe_subprocess_kwargs(),
        )
        if proc.returncode == 0:
            return (vendor, is_hevc10, True, "")
        err = (proc.stderr or "").strip()
        return (vendor, is_hevc10, False, err)
    except subprocess.TimeoutExpired:
        return (vendor, is_hevc10, False, "逾時")
    except Exception as exc:
        return (vendor, is_hevc10, False, str(exc))


def run_gpu_detection() -> GPUCheckResult:
    """Fast parallel GPU and H.264 / HEVC 10-bit encoder capability probe."""
    ffmpeg_path = get_tool_path("ffmpeg.exe")
    ffmpeg_found = os.path.exists(ffmpeg_path) or bool(shutil.which("ffmpeg"))

    tests = [
        ("NVIDIA", "h264_nvenc", False),
        ("NVIDIA", "hevc_nvenc", True),
        ("AMD", "h264_amf", False),
        ("AMD", "hevc_amf", True),
        ("Intel", "h264_qsv", False),
        ("Intel", "hevc_qsv", True),
    ]

    h264_ok: List[str] = []
    hevc10_ok: List[str] = []
    errors: dict = {}

    with ThreadPoolExecutor(max_workers=7) as pool:
        gpu_future = pool.submit(detect_gpu_names)
        enc_futures = (
            [pool.submit(_test_encoder, ffmpeg_path, v, enc, h10) for v, enc, h10 in tests]
            if ffmpeg_found
            else []
        )
        gpu_names = gpu_future.result()
        for fut in enc_futures:
            vendor, is_hevc10, ok, err = fut.result()
            if ok:
                if is_hevc10:
                    hevc10_ok.append(vendor)
                else:
                    h264_ok.append(vendor)
            else:
                errors[(vendor, is_hevc10)] = err

    report: List[str] = ["【硬體偵測】"]
    if gpu_names:
        for g in gpu_names:
            report.append(f"• {g}")
    else:
        report.append("• 無法讀取顯示卡列表")

    report.append("\n【硬體編碼器診斷 (H.264 / HDR 10-bit HEVC)】")
    if not ffmpeg_found:
        report.append(f"❌ 嚴重警告：找不到 ffmpeg！\n搜尋路徑: {os.path.dirname(ffmpeg_path) or 'PATH'}")
    else:
        for vendor in ("NVIDIA", "AMD", "Intel"):
            s_264 = "✅ 可用" if vendor in h264_ok else "❌ 不可用"
            s_265 = "✅ 支援 10-bit" if vendor in hevc10_ok else "❌ 不支援"
            report.append(f"• {vendor:<6} | H.264: {s_264} | HEVC HDR: {s_265}")

    rec_vendor = "CPU"
    report.append("\n【推薦模式】")
    if "NVIDIA" in h264_ok:
        rec_vendor = "NVIDIA"
        report.append("★ 偵測到 NVIDIA NVENC，已自動選擇最佳硬體加速模式。")
    elif "AMD" in h264_ok:
        rec_vendor = "AMD"
        report.append("★ 偵測到 AMD AMF，已自動切換至加速模式。")
    elif "Intel" in h264_ok:
        rec_vendor = "Intel"
        report.append("★ 偵測到 Intel QuickSync，已自動切換至加速模式。")
    else:
        report.append("未偵測到可用 GPU 硬體編碼，建議使用 CPU 模式。")

    return GPUCheckResult(
        report="\n".join(report),
        recommended_vendor=rec_vendor,
        gpu_names=gpu_names,
        h264_vendors=h264_ok,
        hevc10_vendors=hevc10_ok,
        ffmpeg_found=ffmpeg_found,
    )


class GPUCheckThread(QThread):
    finished = pyqtSignal(object)  # GPUCheckResult

    def __init__(self, silent: bool = False, parent=None):
        super().__init__(parent)
        self.silent = silent

    def run(self):
        result = run_gpu_detection()
        if not self.isInterruptionRequested():
            self.finished.emit(result)
