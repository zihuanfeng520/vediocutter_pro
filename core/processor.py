from collections import deque
import os
import subprocess
import threading
import time
from typing import Deque, List, Optional, Tuple

from PyQt6.QtCore import QThread, pyqtSignal

from core.ffmpeg_builder import CutSegment, ExportConfig, build_ffmpeg_command
from core.utils import get_tool_path, safe_subprocess_kwargs, unique_output_path


class VideoProcessor(QThread):
    """
    Executes single-cut, multi-segment separate export, or multi-segment merged export.
    - Reads structured progress via `-progress pipe:1` (percent, speed, fps, ETA).
    - Reads stderr on a daemon thread so pipes never deadlock and full error details are preserved.
    - Automatically falls back from GPU decode/scale to CPU decode + GPU encode if hwaccel fails.
    - Supports clean cancellation and partial output cleanup.
    """

    progress_detail = pyqtSignal(int, str)       # (percent 0..100, status text e.g. "45% · 3.8x · 剩餘 8s")
    finished = pyqtSignal(bool, str, str, list)  # (success, message, error_detail, output_paths)

    def __init__(self, config: ExportConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self._process: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()
        self._cancelled = False

    def stop(self):
        """Gracefully stop running FFmpeg process."""
        self._cancelled = True
        with self._lock:
            proc = self._process
        if proc and proc.poll() is None:
            try:
                if proc.stdin:
                    proc.stdin.write("q\n")
                    proc.stdin.flush()
            except Exception:
                pass
            try:
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.terminate()
                    proc.wait(timeout=1.5)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass

    def _run_ffmpeg_single(
        self,
        cmd: List[str],
        expected_out_duration: float,
        base_weight: float,
        weight_span: float,
        label_prefix: str = "",
    ) -> Tuple[int, str]:
        stderr_tail: Deque[str] = deque(maxlen=30)

        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            **safe_subprocess_kwargs(),
        )
        with self._lock:
            self._process = proc

        def _drain_stderr():
            if not proc.stderr:
                return
            for line in proc.stderr:
                s = line.strip()
                if s:
                    stderr_tail.append(s)

        err_thread = threading.Thread(target=_drain_stderr, daemon=True)
        err_thread.start()

        start_wall = time.monotonic()
        cur_out_sec = 0.0
        cur_speed = ""
        cur_fps = ""

        if proc.stdout:
            for raw_line in proc.stdout:
                if self._cancelled:
                    break
                line = raw_line.strip()
                if "=" not in line:
                    continue
                key, val = line.split("=", 1)
                if key == "out_time_us":
                    try:
                        us = int(val)
                        if us >= 0:
                            cur_out_sec = us / 1_000_000.0
                    except ValueError:
                        pass
                elif key == "speed":
                    cur_speed = val.strip()
                elif key == "fps":
                    cur_fps = val.strip()
                elif key == "progress":
                    seg_frac = (
                        min(1.0, cur_out_sec / expected_out_duration)
                        if expected_out_duration > 0
                        else 0.0
                    )
                    if val == "end":
                        seg_frac = 1.0
                    overall_pct = int(min(99 if val != "end" else 100, (base_weight + seg_frac * weight_span) * 100))

                    # Estimate ETA
                    eta_str = ""
                    elapsed = time.monotonic() - start_wall
                    if seg_frac > 0.03 and elapsed > 0.4 and val != "end":
                        rem = max(0.0, elapsed * (1.0 - seg_frac) / seg_frac)
                        eta_str = f" · 剩餘 {int(rem)}s" if rem < 60 else f" · 剩餘 {int(rem // 60)}m{int(rem % 60):02d}s"

                    parts = [f"{label_prefix}{overall_pct}%"]
                    if cur_speed and cur_speed != "N/A":
                        parts.append(cur_speed)
                    if cur_fps and cur_fps not in ("0", "0.0", "0.00", "N/A"):
                        parts.append(f"{cur_fps} fps")
                    status = " · ".join(parts) + eta_str
                    self.progress_detail.emit(overall_pct, status)

        ret = proc.wait()
        err_thread.join(timeout=2.0)
        with self._lock:
            self._process = None
        return ret, "\n".join(stderr_tail)

    def _encode_segment_with_fallback(
        self,
        segment: CutSegment,
        out_path: str,
        base_weight: float,
        weight_span: float,
        label_prefix: str = "",
    ) -> Tuple[bool, str]:
        eff_speed = self.config.speed if self.config.mode == "compress" else 1.0
        expected_dur = max(0.05, segment.duration / max(0.1, eff_speed))

        cmd = build_ffmpeg_command(
            self.config,
            segment,
            out_path,
            use_hw_decode=True,
            use_cuda_scale=True,
        )
        ret, err = self._run_ffmpeg_single(cmd, expected_dur, base_weight, weight_span, label_prefix)
        if self._cancelled:
            return False, "cancelled"
        if ret == 0:
            return True, ""

        # Automatic fallback: if GPU hwaccel decode/scale failed in compress mode,
        # retry once with CPU decode/scale while keeping GPU encoding!
        if self.config.mode == "compress" and self.config.gpu_vendor != "CPU":
            self._safe_remove(out_path)
            self.progress_detail.emit(
                int(base_weight * 100),
                f"{label_prefix}硬解相容性回退，改用 CPU 解碼 + {self.config.gpu_vendor} 編碼...",
            )
            fallback_cmd = build_ffmpeg_command(
                self.config,
                segment,
                out_path,
                use_hw_decode=False,
                use_cuda_scale=False,
            )
            ret2, err2 = self._run_ffmpeg_single(
                fallback_cmd, expected_dur, base_weight, weight_span, label_prefix
            )
            if self._cancelled:
                return False, "cancelled"
            if ret2 == 0:
                return True, ""
            return False, err2 or err

        return False, err

    def _concat_files(self, part_paths: List[str], final_output: str) -> Tuple[bool, str]:
        out_dir = os.path.dirname(final_output) or "."
        list_file = os.path.join(out_dir, f".tmp_concat_{os.getpid()}_{int(time.time()*1000)}.txt")
        try:
            with open(list_file, "w", encoding="utf-8") as f:
                for p in part_paths:
                    escaped = p.replace("\\", "/").replace("'", "'\\''")
                    f.write(f"file '{escaped}'\n")
            ffmpeg_path = get_tool_path("ffmpeg.exe")
            fmt = self.config.output_format.lower().lstrip(".")
            cmd = [
                ffmpeg_path,
                "-hide_banner",
                "-v", "warning",
                "-f", "concat",
                "-safe", "0",
                "-i", list_file,
                "-map", "0:v:0",
                "-map", "0:a?" if self.config.keep_all_audio else "0:a:0?",
                "-c", "copy",
            ]
            if fmt in ("mp4", "mov"):
                cmd.extend(["-movflags", "+faststart"])
            cmd.extend(["-progress", "pipe:1", "-nostats", "-y", final_output])
            ret, err = self._run_ffmpeg_single(cmd, 1.0, 0.92, 0.08, "合併中 ")
            if self._cancelled:
                return False, "cancelled"
            return ret == 0, err
        finally:
            self._safe_remove(list_file)

    @staticmethod
    def _safe_remove(path: str):
        try:
            if path and os.path.exists(path):
                os.remove(path)
        except OSError:
            pass

    def run(self):
        created_files: List[str] = []
        temp_files: List[str] = []
        try:
            segments = self.config.segments
            if not segments:
                self.finished.emit(False, "沒有有效的剪輯片段。", "", [])
                return

            total_dur = sum(max(0.05, s.duration) for s in segments)

            # Single segment export
            if len(segments) == 1:
                out_path = self.config.output_path
                ok, err = self._encode_segment_with_fallback(segments[0], out_path, 0.0, 1.0)
                if self._cancelled:
                    self._safe_remove(out_path)
                    self.finished.emit(False, "已取消剪輯。", "", [])
                    return
                if ok:
                    self.progress_detail.emit(100, "100% · 完成")
                    self.finished.emit(True, "影片剪輯完成！", "", [out_path])
                else:
                    self._safe_remove(out_path)
                    self.finished.emit(False, "剪輯失敗，請查看下方詳細錯誤資訊。", err, [])
                return

            # Multi-segment MERGED export
            if self.config.merge_segments:
                out_dir = os.path.dirname(self.config.output_path) or "."
                ext = os.path.splitext(self.config.output_path)[1] or f".{self.config.output_format}"
                ts = int(time.time() * 1000)
                acc_weight = 0.0
                for idx, seg in enumerate(segments, start=1):
                    seg_weight = (max(0.05, seg.duration) / total_dur) * 0.92
                    tmp_path = os.path.join(out_dir, f".tmp_cut_{ts}_{idx}{ext}")
                    temp_files.append(tmp_path)
                    ok, err = self._encode_segment_with_fallback(
                        seg, tmp_path, acc_weight, seg_weight, f"片段 {idx}/{len(segments)} · "
                    )
                    if self._cancelled:
                        for t in temp_files:
                            self._safe_remove(t)
                        self.finished.emit(False, "已取消剪輯。", "", [])
                        return
                    if not ok:
                        for t in temp_files:
                            self._safe_remove(t)
                        self.finished.emit(
                            False, f"處理第 {idx} 段時發生錯誤。", err, []
                        )
                        return
                    acc_weight += seg_weight

                ok, err = self._concat_files(temp_files, self.config.output_path)
                for t in temp_files:
                    self._safe_remove(t)
                if self._cancelled:
                    self._safe_remove(self.config.output_path)
                    self.finished.emit(False, "已取消剪輯。", "", [])
                    return
                if ok:
                    self.progress_detail.emit(100, "100% · 合併完成")
                    self.finished.emit(
                        True, f"已成功合併 {len(segments)} 個片段！", "", [self.config.output_path]
                    )
                else:
                    self._safe_remove(self.config.output_path)
                    self.finished.emit(False, "合併片段失敗。", err, [])
                return

            # Multi-segment SEPARATE export
            base_dir = os.path.dirname(self.config.output_path)
            stem, ext = os.path.splitext(os.path.basename(self.config.output_path))
            if not ext:
                ext = f".{self.config.output_format}"

            acc_weight = 0.0
            for idx, seg in enumerate(segments, start=1):
                seg_weight = max(0.05, seg.duration) / total_dur
                raw_part = os.path.join(base_dir, f"{stem}_part{idx}{ext}")
                part_path = unique_output_path(raw_part, expected_ext=ext)
                ok, err = self._encode_segment_with_fallback(
                    seg, part_path, acc_weight, seg_weight, f"片段 {idx}/{len(segments)} · "
                )
                if self._cancelled:
                    self._safe_remove(part_path)
                    self.finished.emit(False, "已取消批次剪輯。", "", created_files)
                    return
                if not ok:
                    self._safe_remove(part_path)
                    self.finished.emit(
                        False, f"匯出第 {idx} 段時發生錯誤。", err, created_files
                    )
                    return
                created_files.append(part_path)
                acc_weight += seg_weight

            self.progress_detail.emit(100, "100% · 全部完成")
            self.finished.emit(
                True, f"已成功批次匯出 {len(created_files)} 個片段！", "", created_files
            )
        except Exception as exc:
            for t in temp_files:
                self._safe_remove(t)
            self.finished.emit(False, f"執行錯誤：{exc}", str(exc), created_files)
