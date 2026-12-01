import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.ffmpeg_builder import (
    CutSegment,
    ExportConfig,
    build_atempo_chain,
    build_ffmpeg_command,
    build_scale_filter,
    check_copy_compatibility_warning,
    estimate_file_size_mb,
)
from core.gpu_detector import run_gpu_detection
from core.probe import AudioStreamInfo, VideoInfo, parse_frame_rate, probe_video
from core.utils import (
    format_duration_badge,
    format_time,
    get_tool_path,
    parse_timecode,
    safe_subprocess_kwargs,
    scan_video_folder,
    unique_output_path,
)


class TestUtilsAndProbe(unittest.TestCase):
    def test_format_and_parse_time(self):
        self.assertEqual(format_time(0), "00:00:00")
        self.assertEqual(format_time(65.432, show_ms=True), "00:01:05.432")
        self.assertEqual(format_time(3661.999, show_ms=True), "01:01:01.999")
        self.assertEqual(format_duration_badge(75), "01:15")
        self.assertEqual(format_duration_badge(3665), "1:01:05")

        self.assertAlmostEqual(parse_timecode("00:01:05.500"), 65.5)
        self.assertAlmostEqual(parse_timecode("02:30"), 150.0)
        self.assertAlmostEqual(parse_timecode("12.25"), 12.25)
        self.assertIsNone(parse_timecode("not-a-time"))

    def test_safe_parse_frame_rate(self):
        self.assertAlmostEqual(parse_frame_rate("60000/1001"), 59.9400599, places=4)
        self.assertEqual(parse_frame_rate("0/0"), 0.0)
        self.assertEqual(parse_frame_rate("N/A"), 0.0)
        self.assertEqual(parse_frame_rate("__import__('os').system('echo hack')"), 0.0)

    def test_unique_output_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            p1 = unique_output_path(os.path.join(tmp, "clip"), expected_ext="mp4")
            self.assertTrue(p1.endswith("clip.mp4"))
            open(p1, "wb").close()
            p2 = unique_output_path(p1, expected_ext="mp4")
            self.assertTrue(p2.endswith("clip_1.mp4"))

    def test_scan_video_folder_multiple_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("a.mp4", "b.MKV", "c.webm", "d.ts", "e.mov", "ignore.txt", "pic.png"):
                open(os.path.join(tmp, name), "wb").close()
            found = sorted(os.path.basename(p) for p in scan_video_folder(tmp))
            self.assertEqual(found, ["a.mp4", "b.MKV", "c.webm", "d.ts", "e.mov"])


class TestFFmpegBuilderAndEstimate(unittest.TestCase):
    def test_scale_filter_even_and_portrait(self):
        landscape = VideoInfo(path="a.mp4", width=3840, height=2160)
        portrait = VideoInfo(path="b.mp4", width=1080, height=1920)
        self.assertEqual(build_scale_filter("1080p", landscape), "scale=1920:-2")
        self.assertEqual(build_scale_filter("1080p", landscape, use_cuda_scale=True), "scale_cuda=1920:-2")
        self.assertEqual(build_scale_filter("1080p", portrait), "scale=-2:1920")
        self.assertIsNone(build_scale_filter("原始", landscape))

    def test_atempo_chain(self):
        self.assertEqual(build_atempo_chain(1.0), "")
        self.assertEqual(build_atempo_chain(2.0), "atempo=2")
        self.assertEqual(build_atempo_chain(4.0), "atempo=2,atempo=2")
        self.assertEqual(build_atempo_chain(0.25), "atempo=0.5,atempo=0.5")

    def test_copy_command_has_no_hwaccel_and_preserves_audio(self):
        vinfo = VideoInfo(
            path="in.mp4",
            width=1920,
            height=1080,
            audio_streams=[AudioStreamInfo(index=1), AudioStreamInfo(index=2)],
        )
        cfg = ExportConfig(
            input_path="in.mp4",
            output_path="out.mp4",
            mode="copy",
            gpu_vendor="NVIDIA",
            keep_all_audio=True,
            video_info=vinfo,
        )
        cmd = build_ffmpeg_command(cfg, CutSegment(1.0, 5.0), "out.mp4", ffmpeg_path="ffmpeg")
        self.assertNotIn("-hwaccel", cmd)
        self.assertIn("-avoid_negative_ts", cmd)
        self.assertIn("+faststart", cmd)
        self.assertIn("0:a?", cmd)

    def test_compress_no_audio_uses_an(self):
        vinfo = VideoInfo(path="mute.mp4", width=1280, height=720, audio_streams=[])
        cfg = ExportConfig(
            input_path="mute.mp4",
            output_path="out.mp4",
            mode="compress",
            speed=2.0,
            gpu_vendor="CPU",
            video_info=vinfo,
        )
        cmd = build_ffmpeg_command(cfg, CutSegment(0.0, 4.0), "out.mp4", ffmpeg_path="ffmpeg")
        self.assertIn("-an", cmd)
        self.assertNotIn("-af", cmd)

    def test_compress_amd_uses_d3d11va_and_x265_lossless(self):
        vinfo = VideoInfo(path="hdr.mp4", width=1920, height=1080, is_hdr=True, color_transfer="arib-std-b67")
        cfg_amd = ExportConfig(input_path="hdr.mp4", output_path="o.mp4", mode="compress", gpu_vendor="AMD", video_info=vinfo)
        cmd_amd = build_ffmpeg_command(cfg_amd, CutSegment(0, 2), "o.mp4", ffmpeg_path="ffmpeg")
        self.assertIn("d3d11va", cmd_amd)
        self.assertNotIn("dxva2", cmd_amd)

        cfg_x265 = ExportConfig(
            input_path="hdr.mp4", output_path="o.mp4", mode="compress", gpu_vendor="CPU",
            keep_hdr=True, quality=0, video_info=vinfo,
        )
        cmd_x265 = build_ffmpeg_command(cfg_x265, CutSegment(0, 2), "o.mp4", ffmpeg_path="ffmpeg")
        self.assertIn("lossless=1", cmd_x265)
        self.assertIn("arib-std-b67", cmd_x265)

    def test_estimate_file_size_manual_bitrate_not_downscaled(self):
        vinfo = VideoInfo(
            path="a.mp4", duration=60, bitrate_kbps=20000, width=3840, height=2160,
            audio_streams=[AudioStreamInfo(index=1)],
        )
        s_orig, _ = estimate_file_size_mb(vinfo, 10.0, "compress", bitrate_kbps=8000, resolution="原始")
        s_720, _ = estimate_file_size_mb(vinfo, 10.0, "compress", bitrate_kbps=8000, resolution="720p")
        self.assertAlmostEqual(s_orig, s_720, places=3)

    def test_copy_compat_warning(self):
        vinfo = VideoInfo(path="a.webm", video_codec="vp9")
        self.assertIsNotNone(check_copy_compatibility_warning(vinfo, "mp4"))
        self.assertIsNone(check_copy_compatibility_warning(vinfo, "mkv"))


class TestRealFFmpegIntegration(unittest.TestCase):
    def test_probe_and_gpu_detection_and_cut(self):
        ffmpeg = get_tool_path("ffmpeg.exe")
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "sample.mp4")
            # Generate 4s 640x360 testsrc2 video + sine audio
            res = subprocess.run(
                [
                    ffmpeg, "-y", "-v", "error",
                    "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=4",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    sample,
                ],
                capture_output=True,
                text=True,
                **safe_subprocess_kwargs(),
            )
            self.assertEqual(res.returncode, 0, res.stderr)

            info = probe_video(sample)
            self.assertEqual(info.width, 640)
            self.assertEqual(info.height, 360)
            self.assertAlmostEqual(info.fps, 30.0, delta=0.5)
            self.assertAlmostEqual(info.duration, 4.0, delta=0.3)
            self.assertTrue(info.has_audio)

            # Fast GPU detection should finish cleanly
            gpu_res = run_gpu_detection()
            self.assertTrue(gpu_res.ffmpeg_found)
            self.assertIn(gpu_res.recommended_vendor, ("CPU", "NVIDIA", "AMD", "Intel"))


if __name__ == "__main__":
    unittest.main()
