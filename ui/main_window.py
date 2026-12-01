import os
import subprocess
import sys
import time
from typing import List, Optional

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QPropertyAnimation,
    QSettings,
    Qt,
    QThread,
    QTimer,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QDragEnterEvent, QDropEvent, QIcon, QImage, QKeyEvent, QPainter, QPixmap
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.ffmpeg_builder import (
    CutSegment,
    ExportConfig,
    check_copy_compatibility_warning,
    estimate_file_size_mb,
)
from core.gpu_detector import GPUCheckResult, GPUCheckThread
from core.probe import ProbeThread, VideoInfo
from core.processor import VideoProcessor
from core.thumbnails import extract_first_frame
from core.utils import (
    VIDEO_FILE_FILTER,
    build_default_cut_path,
    format_time,
    get_tool_path,
    is_video_file,
    parse_timecode,
    unique_output_path,
)
from ui import icons, theme as T
from ui.playlist_panel import PlaylistPanel
from ui.settings_panel import SettingsPanel
from ui.styles import DARK_STYLESHEET
from ui.timeline import DualRangeTimeline
from ui.widgets import TimecodeCapsule


_SHORTCUT_ROWS = [
    ("Space", "播放 / 暫停"),
    ("← / →", "依微調精度後退 / 前進"),
    ("Shift + ← / →", "大步跳轉 ±5 秒"),
    (", / .", "逐幀後退 / 前進 (1/fps 秒)"),
    ("J / K / L", "快退 2 秒 / 暫停 / 切換倍速"),
    ("M", "靜音切換"),
    ("時間軸滾輪", "依微調精度微調游標"),
    ("I 或 [", "設為開始時間 (IN)"),
    ("O 或 ]", "設為結束時間 (OUT)"),
    ("PageUp / PageDown", "上一部 / 下一部影片"),
    ("Ctrl + S", "開始剪輯"),
    ("Esc", "退出輸入框焦點"),
]


class ShortcutsDialog(QDialog):
    """Dark-themed two-column keyboard shortcuts reference dialog."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("鍵盤快捷鍵")
        self.setFixedWidth(420)
        self.setStyleSheet(DARK_STYLESHEET)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        hdr = QLabel("鍵盤快捷鍵")
        hdr.setObjectName("PrimaryTitle")
        root.addWidget(hdr)

        card = QFrame()
        card.setObjectName("SurfaceCard")
        grid = QGridLayout(card)
        grid.setContentsMargins(14, 12, 14, 12)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)

        for r, (key_txt, desc_txt) in enumerate(_SHORTCUT_ROWS):
            k_lbl = QLabel(key_txt)
            k_lbl.setStyleSheet(
                f"color: {T.ACCENT}; font-family: {T.FONT_MONO}; font-size: 11px; font-weight: 600;"
            )
            d_lbl = QLabel(desc_txt)
            d_lbl.setObjectName("SecondaryText")
            grid.addWidget(k_lbl, r, 0)
            grid.addWidget(d_lbl, r, 1)

        root.addWidget(card)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        ok_btn = QPushButton("關閉")
        ok_btn.setObjectName("SecondaryBtn")
        ok_btn.setFixedSize(80, 32)
        ok_btn.clicked.connect(self.accept)
        btn_row.addWidget(ok_btn)
        root.addLayout(btn_row)


class FirstFrameThread(QThread):
    """Fast exact frame-0 extractor via FFmpeg (ensures instant preview without black screen)."""

    ready = pyqtSignal(str, QImage)

    def __init__(self, video_path: str, parent=None):
        super().__init__(parent)
        self.video_path = video_path

    def run(self):
        img = extract_first_frame(self.video_path, max_width=1280)
        if not self.isInterruptionRequested() and not img.isNull():
            self.ready.emit(self.video_path, img)


class FirstFramePoster(QWidget):
    """Aspect-ratio-preserving first-frame display with 150ms smooth fade-in on load."""

    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmap: Optional[QPixmap] = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(1.0)
        self.setGraphicsEffect(self._opacity)

        self._fade_anim = QPropertyAnimation(self._opacity, b"opacity", self)
        self._fade_anim.setDuration(150)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def set_image(self, image: Optional[QImage], fade: bool = False):
        if image is not None and not image.isNull():
            self._pixmap = QPixmap.fromImage(image)
            if fade:
                self._fade_anim.stop()
                self._opacity.setOpacity(0.0)
                self._fade_anim.setStartValue(0.0)
                self._fade_anim.setEndValue(1.0)
                self._fade_anim.start()
            else:
                self._opacity.setOpacity(1.0)
        else:
            self._pixmap = None
            self._opacity.setOpacity(1.0)
        self.update()

    def has_image(self) -> bool:
        return self._pixmap is not None and not self._pixmap.isNull()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor("#000000"))
        if self._pixmap and not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)


class VideoCutter(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("VideoCutter", "VideoCutterPro")

        # Media & state
        self.video_path: Optional[str] = None
        self.video_info: Optional[VideoInfo] = None
        self.segments: List[CutSegment] = []
        self.gpu_result: Optional[GPUCheckResult] = None

        # Background threads
        self.probe_thread: Optional[ProbeThread] = None
        self.first_frame_thread: Optional[FirstFrameThread] = None
        self.gpu_checker: Optional[GPUCheckThread] = None
        self.processor: Optional[VideoProcessor] = None

        # First-frame state
        self._awaiting_first_frame: bool = False

        # Throttled seeking timer (35ms)
        self._pending_seek_ms: Optional[int] = None
        self._seek_timer = QTimer(self)
        self._seek_timer.setSingleShot(True)
        self._seek_timer.setInterval(35)
        self._seek_timer.timeout.connect(self._flush_pending_seek)

        # Volume & preview-segment state
        self._is_muted: bool = False
        self._segment_preview_active: bool = False

        self.setAcceptDrops(True)
        self._init_ui()
        self._restore_settings()
        QApplication.instance().installEventFilter(self)

        # Silent GPU auto-detection on first launch
        if not self.settings.value("gpu_detected_once", False, type=bool):
            QTimer.singleShot(300, lambda: self.start_gpu_check(silent=True))

    # --- Drag & Drop (Files AND Folders) ---
    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        if self._is_exporting():
            QMessageBox.information(self, "提示", "目前正在剪輯中，請待完成或取消後再切換影片。")
            return
        urls = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if not urls:
            return

        for path in urls:
            if os.path.isdir(path):
                found = self.playlist_panel.load_folder(path, auto_select_first=True)
                if not found:
                    QMessageBox.information(self, "提示", "此資料夾中未找到支援格式的影片檔案。")
                return

        video_files = [p for p in urls if is_video_file(p)]
        if video_files:
            self.playlist_panel.load_single_files(video_files)
            self.load_video(video_files[0])
        else:
            QMessageBox.warning(self, "提示", "拖放的檔案不是支援的影片格式。")

    # --- UI Construction ---
    def _init_ui(self):
        self.setWindowTitle("VideoCutter Pro")
        self.resize(1440, 900)
        self.setMinimumSize(1080, 680)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        icon_path = get_tool_path("app.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.setStyleSheet(DARK_STYLESHEET)

        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(12, 6, 12, 12)
        root_layout.setSpacing(8)

        # Slim 36px top utility bar (left/right sidebar toggles, subtle filename, shortcuts)
        top_bar = QWidget()
        top_bar.setFixedHeight(32)
        tb_lay = QHBoxLayout(top_bar)
        tb_lay.setContentsMargins(0, 0, 0, 0)
        tb_lay.setSpacing(8)

        self.btn_toggle_playlist = QPushButton()
        self.btn_toggle_playlist.setObjectName("IconBtn")
        self.btn_toggle_playlist.setCheckable(True)
        self.btn_toggle_playlist.setChecked(True)
        self.btn_toggle_playlist.setFixedSize(30, 30)
        self.btn_toggle_playlist.setIcon(icons.get_icon("sidebar_left", T.TEXT_SECONDARY, 16))
        self.btn_toggle_playlist.setToolTip("顯示 / 隱藏播放清單")
        self.btn_toggle_playlist.clicked.connect(self._toggle_playlist_visibility)
        tb_lay.addWidget(self.btn_toggle_playlist)

        self.header_title_label = QLabel("拖放影片或開啟資料夾開始剪輯")
        self.header_title_label.setObjectName("SecondaryText")
        tb_lay.addWidget(self.header_title_label, 1)

        self.btn_shortcuts = QPushButton()
        self.btn_shortcuts.setObjectName("IconBtn")
        self.btn_shortcuts.setFixedSize(30, 30)
        self.btn_shortcuts.setIcon(icons.get_icon("keyboard", T.TEXT_SECONDARY, 16))
        self.btn_shortcuts.setToolTip("鍵盤快捷鍵一覽")
        self.btn_shortcuts.clicked.connect(self._show_shortcuts_dialog)
        tb_lay.addWidget(self.btn_shortcuts)

        self.btn_toggle_settings = QPushButton()
        self.btn_toggle_settings.setObjectName("IconBtn")
        self.btn_toggle_settings.setCheckable(True)
        self.btn_toggle_settings.setChecked(True)
        self.btn_toggle_settings.setFixedSize(30, 30)
        self.btn_toggle_settings.setIcon(icons.get_icon("sidebar_right", T.TEXT_SECONDARY, 16))
        self.btn_toggle_settings.setToolTip("顯示 / 隱藏設定面板")
        self.btn_toggle_settings.clicked.connect(self._toggle_settings_visibility)
        tb_lay.addWidget(self.btn_toggle_settings)

        root_layout.addWidget(top_bar)

        # 3-Column Splitter: Left 280px | Center Flex | Right 320px
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        # 1. Left: Playlist Panel
        self.playlist_panel = PlaylistPanel()
        self.playlist_panel.openFileRequested.connect(self.select_video)
        self.playlist_panel.openFolderRequested.connect(self.select_folder)
        self.playlist_panel.videoSelected.connect(self._on_playlist_video_selected)
        self.splitter.addWidget(self.playlist_panel)

        # 2. Center: Borderless Video Preview + Unified Floating Control Bar
        center_widget = QWidget()
        center_layout = QVBoxLayout(center_widget)
        center_layout.setContentsMargins(6, 0, 6, 0)
        center_layout.setSpacing(10)

        # Video container (borderless #000000 rounded 8px)
        video_frame = QFrame()
        video_frame.setObjectName("VideoContainer")
        vf_layout = QVBoxLayout(video_frame)
        vf_layout.setContentsMargins(0, 0, 0, 0)

        self.video_stack = QStackedWidget()
        self.poster_preview = FirstFramePoster()
        self.poster_preview.clicked.connect(self.toggle_play)

        self.video_widget = QVideoWidget()
        self.video_widget.setStyleSheet("background-color: #000000;")
        self.video_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.video_stack.addWidget(self.poster_preview)  # 0: instant first frame
        self.video_stack.addWidget(self.video_widget)    # 1: GPU hardware playback
        self.video_stack.setCurrentIndex(0)
        vf_layout.addWidget(self.video_stack)
        center_layout.addWidget(video_frame, 1)

        # Media player setup
        self.media_player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.media_player.setAudioOutput(self.audio_output)
        self.media_player.setVideoOutput(self.video_widget)
        self.media_player.positionChanged.connect(self._on_player_position_changed)
        self.media_player.durationChanged.connect(self._on_player_duration_changed)
        self.media_player.playbackStateChanged.connect(self._on_playback_state_changed)

        # Unified Floating Control Bar
        controls_card = QFrame()
        controls_card.setObjectName("ControlBar")
        cc_layout = QVBoxLayout(controls_card)
        cc_layout.setContentsMargins(16, 12, 16, 12)
        cc_layout.setSpacing(10)

        # Row 1: [Current / Total]  [StepBack PrevFrame (Play44) NextFrame StepFwd]  [Step Rate Loop Mute Vol]
        transport_row = QHBoxLayout()
        transport_row.setContentsMargins(0, 0, 0, 0)
        transport_row.setSpacing(6)

        # Left time display
        time_box = QHBoxLayout()
        time_box.setSpacing(4)
        self.current_time_label = QLabel("00:00:00.000")
        self.current_time_label.setObjectName("MonoTimePrimary")
        time_box.addWidget(self.current_time_label)

        sep_lbl = QLabel("/")
        sep_lbl.setObjectName("SecondaryText")
        time_box.addWidget(sep_lbl)

        self.duration_label = QLabel("00:00:00.000")
        self.duration_label.setObjectName("MonoTimeSecondary")
        time_box.addWidget(self.duration_label)
        transport_row.addLayout(time_box)

        transport_row.addStretch(1)

        # Center hero transport controls
        self.step_back_btn = QPushButton()
        self.step_back_btn.setObjectName("IconBtn")
        self.step_back_btn.setFixedSize(34, 34)
        self.step_back_btn.setIcon(icons.get_icon("step_back", T.TEXT_SECONDARY, 16))
        self.step_back_btn.setToolTip("後退一步　←")
        self.step_back_btn.clicked.connect(lambda: self.step_video("back"))
        transport_row.addWidget(self.step_back_btn)

        self.frame_back_btn = QPushButton()
        self.frame_back_btn.setObjectName("IconBtn")
        self.frame_back_btn.setFixedSize(34, 34)
        self.frame_back_btn.setIcon(icons.get_icon("prev_frame", T.TEXT_PRIMARY, 16))
        self.frame_back_btn.setToolTip("上一幀　,")
        self.frame_back_btn.clicked.connect(lambda: self.step_frame(-1))
        transport_row.addWidget(self.frame_back_btn)

        self.play_btn = QPushButton()
        self.play_btn.setObjectName("PlayHeroBtn")
        self.play_btn.setFixedSize(44, 44)
        self.play_btn.setIcon(icons.get_icon("play", T.ACCENT_TEXT, 20))
        self.play_btn.setToolTip("播放 / 暫停　Space")
        self.play_btn.clicked.connect(self.toggle_play)
        transport_row.addWidget(self.play_btn)

        self.frame_fwd_btn = QPushButton()
        self.frame_fwd_btn.setObjectName("IconBtn")
        self.frame_fwd_btn.setFixedSize(34, 34)
        self.frame_fwd_btn.setIcon(icons.get_icon("next_frame", T.TEXT_PRIMARY, 16))
        self.frame_fwd_btn.setToolTip("下一幀　.")
        self.frame_fwd_btn.clicked.connect(lambda: self.step_frame(1))
        transport_row.addWidget(self.frame_fwd_btn)

        self.step_fwd_btn = QPushButton()
        self.step_fwd_btn.setObjectName("IconBtn")
        self.step_fwd_btn.setFixedSize(34, 34)
        self.step_fwd_btn.setIcon(icons.get_icon("step_fwd", T.TEXT_SECONDARY, 16))
        self.step_fwd_btn.setToolTip("前進一步　→")
        self.step_fwd_btn.clicked.connect(lambda: self.step_video("fwd"))
        transport_row.addWidget(self.step_fwd_btn)

        transport_row.addStretch(1)

        # Right: step precision, preview speed, preview segment, volume
        self.step_combo = QComboBox()
        self.step_combo.addItems(["0.1s", "0.3s", "0.5s", "1.0s", "5.0s"])
        self.step_combo.setCurrentIndex(2)
        self.step_combo.setFixedSize(62, 28)
        self.step_combo.setToolTip("步進微調精度")
        transport_row.addWidget(self.step_combo)

        self.preview_rate_combo = QComboBox()
        self.preview_rate_combo.addItems(["1.0x", "1.5x", "2.0x", "4.0x"])
        self.preview_rate_combo.setFixedSize(62, 28)
        self.preview_rate_combo.setToolTip("預覽倍速　L")
        self.preview_rate_combo.currentIndexChanged.connect(self._apply_preview_rate)
        transport_row.addWidget(self.preview_rate_combo)

        self.preview_seg_btn = QPushButton()
        self.preview_seg_btn.setObjectName("IconBtn")
        self.preview_seg_btn.setFixedSize(32, 32)
        self.preview_seg_btn.setIcon(icons.get_icon("loop_segment", T.TEXT_SECONDARY, 16))
        self.preview_seg_btn.setToolTip("預覽選取片段（從 IN 播至 OUT 自動停止）")
        self.preview_seg_btn.clicked.connect(self.preview_selected_segment)
        transport_row.addWidget(self.preview_seg_btn)

        self.mute_btn = QPushButton()
        self.mute_btn.setObjectName("IconBtn")
        self.mute_btn.setFixedSize(32, 32)
        self.mute_btn.setIcon(icons.get_icon("volume_on", T.TEXT_SECONDARY, 16))
        self.mute_btn.setToolTip("靜音切換　M")
        self.mute_btn.clicked.connect(self.toggle_mute)
        transport_row.addWidget(self.mute_btn)

        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(80)
        self.volume_slider.setFixedWidth(72)
        self.volume_slider.setToolTip("預覽音量")
        self.volume_slider.valueChanged.connect(self._on_volume_changed)
        transport_row.addWidget(self.volume_slider)

        cc_layout.addLayout(transport_row)

        # Row 2: Refined 56px Dual-Range Timeline
        self.timeline = DualRangeTimeline()
        self.timeline.setEnabled(False)
        self.timeline.positionScrubbed.connect(self._on_timeline_scrubbed)
        self.timeline.scrubFinished.connect(self._on_timeline_scrub_finished)
        self.timeline.startChanged.connect(self._on_range_changed)
        self.timeline.endChanged.connect(self._on_range_changed)
        self.timeline.wheelNudge.connect(lambda d: self.step_video("fwd" if d > 0 else "back"))
        cc_layout.addWidget(self.timeline)

        # Row 3: IN Capsule | Duration Pill | OUT Capsule
        capsule_row = QHBoxLayout()
        capsule_row.setContentsMargins(0, 0, 0, 0)
        capsule_row.setSpacing(10)

        self.in_capsule = TimecodeCapsule("IN", "mark_in", "I")
        self.in_capsule.timecodeSubmitted.connect(lambda t: self._apply_timecode_text("start", t))
        self.in_capsule.setFromCurrentClicked.connect(lambda: self.set_from_current("start"))
        self.in_capsule.jumpClicked.connect(lambda: self.seek_to_range("start"))
        self.in_capsule.stepClicked.connect(lambda d: self.adjust_range_time("start", d))
        capsule_row.addWidget(self.in_capsule)

        capsule_row.addStretch(1)

        self.range_info_label = QLabel("長度 00:00:00.000")
        self.range_info_label.setObjectName("DurationPill")
        capsule_row.addWidget(self.range_info_label)

        capsule_row.addStretch(1)

        self.out_capsule = TimecodeCapsule("OUT", "mark_out", "O")
        self.out_capsule.timecodeSubmitted.connect(lambda t: self._apply_timecode_text("end", t))
        self.out_capsule.setFromCurrentClicked.connect(lambda: self.set_from_current("end"))
        self.out_capsule.jumpClicked.connect(lambda: self.seek_to_range("end"))
        self.out_capsule.stepClicked.connect(lambda d: self.adjust_range_time("end", d))
        capsule_row.addWidget(self.out_capsule)

        cc_layout.addLayout(capsule_row)
        center_layout.addWidget(controls_card)
        self.splitter.addWidget(center_widget)

        # 3. Right: Inspector & Export Panel (default 320px)
        self.settings_panel = SettingsPanel()
        self.settings_panel.deleteRequested.connect(self.delete_current_video)
        self.settings_panel.gpuCheckRequested.connect(lambda: self.start_gpu_check(silent=False))
        self.settings_panel.exportRequested.connect(self.process_video)
        self.settings_panel.cancelRequested.connect(self.cancel_processing)
        self.settings_panel.settingsChanged.connect(self._update_estimate_and_warnings)
        self.settings_panel.addSegmentRequested.connect(self.add_current_segment)
        self.settings_panel.removeSegmentRequested.connect(self.remove_segment)
        self.settings_panel.clearSegmentsRequested.connect(self.clear_segments)
        self.settings_panel.segmentSelected.connect(self.jump_to_segment)
        self.splitter.addWidget(self.settings_panel)

        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 3)
        self.splitter.setStretchFactor(2, 0)
        self.splitter.setSizes([280, 840, 320])

        root_layout.addWidget(self.splitter, 1)

        # Playback & cut controls disabled cleanly before any video is loaded
        self._media_controls = [
            self.timeline,
            self.frame_back_btn,
            self.step_back_btn,
            self.play_btn,
            self.step_fwd_btn,
            self.frame_fwd_btn,
            self.preview_rate_combo,
            self.preview_seg_btn,
            self.in_capsule,
            self.out_capsule,
        ]
        self._set_media_controls_enabled(False)

        for cls in (QPushButton, QComboBox, QCheckBox):
            for w in self.findChildren(cls):
                w.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self._on_volume_changed(self.volume_slider.value())

    def _set_media_controls_enabled(self, enabled: bool):
        for w in self._media_controls:
            w.setEnabled(enabled)

    def _toggle_playlist_visibility(self, checked: bool):
        self.playlist_panel.setVisible(checked)

    def _toggle_settings_visibility(self, checked: bool):
        self.settings_panel.setVisible(checked)

    def _show_shortcuts_dialog(self):
        dlg = ShortcutsDialog(self)
        dlg.exec()

    # --- Global Keyboard Shortcuts ---
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and self.isActiveWindow():
            key_event: QKeyEvent = event
            focus_w = QApplication.focusWidget()
            in_text_input = isinstance(focus_w, (QLineEdit, QSpinBox, QDoubleSpinBox))

            if key_event.key() == Qt.Key.Key_Escape and in_text_input:
                focus_w.clearFocus()
                self.setFocus()
                return True

            if not in_text_input:
                if self._handle_shortcut(key_event):
                    return True
        return super().eventFilter(obj, event)

    def _handle_shortcut(self, event: QKeyEvent) -> bool:
        key = event.key()
        mods = event.modifiers()

        if key == Qt.Key.Key_S and (mods & Qt.KeyboardModifier.ControlModifier):
            if self.video_path and not self._is_exporting():
                self.process_video()
            return True

        if key == Qt.Key.Key_PageUp:
            if not self._is_exporting():
                self.playlist_panel.select_previous()
            return True
        if key == Qt.Key.Key_PageDown:
            if not self._is_exporting():
                self.playlist_panel.select_next()
            return True

        if not self.video_path:
            return False

        if key == Qt.Key.Key_Space:
            self.toggle_play()
            return True
        if key == Qt.Key.Key_Left:
            if mods & Qt.KeyboardModifier.ShiftModifier:
                self._nudge_ms(-5000)
            else:
                self.step_video("back")
            return True
        if key == Qt.Key.Key_Right:
            if mods & Qt.KeyboardModifier.ShiftModifier:
                self._nudge_ms(5000)
            else:
                self.step_video("fwd")
            return True
        if key == Qt.Key.Key_Comma:
            self.step_frame(-1)
            return True
        if key == Qt.Key.Key_Period:
            self.step_frame(1)
            return True
        if key in (Qt.Key.Key_I, Qt.Key.Key_BracketLeft):
            self.set_from_current("start")
            return True
        if key in (Qt.Key.Key_O, Qt.Key.Key_BracketRight):
            self.set_from_current("end")
            return True
        if key == Qt.Key.Key_J:
            self._nudge_ms(-2000)
            return True
        if key == Qt.Key.Key_K:
            if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                self.media_player.pause()
            return True
        if key == Qt.Key.Key_L:
            next_idx = (self.preview_rate_combo.currentIndex() + 1) % self.preview_rate_combo.count()
            self.preview_rate_combo.setCurrentIndex(next_idx)
            if self.media_player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                self.toggle_play()
            return True
        if key == Qt.Key.Key_M:
            self.toggle_mute()
            return True

        return False

    # --- File & Folder Selection ---
    def select_video(self):
        if self._is_exporting():
            QMessageBox.information(self, "提示", "目前正在剪輯中，請待完成或取消後再切換影片。")
            return
        start_dir = self.playlist_panel.current_folder() or self.settings.value("last_folder", "", type=str)
        files, _ = QFileDialog.getOpenFileNames(self, "選擇影片檔案", start_dir, VIDEO_FILE_FILTER)
        if files:
            self.settings.setValue("last_folder", os.path.dirname(files[0]))
            self.playlist_panel.load_single_files(files)
            self.load_video(files[0])

    def select_folder(self):
        if self._is_exporting():
            QMessageBox.information(self, "提示", "目前正在剪輯中，請待完成或取消後再切換資料夾。")
            return
        start_dir = self.playlist_panel.current_folder() or self.settings.value("last_folder", "", type=str)
        folder = QFileDialog.getExistingDirectory(self, "選擇影片資料夾", start_dir)
        if folder:
            self.settings.setValue("last_folder", folder)
            found = self.playlist_panel.load_folder(folder, auto_select_first=True)
            if not found:
                QMessageBox.information(self, "提示", "此資料夾中未找到任何支援格式的影片檔案。")

    def _on_playlist_video_selected(self, path: str):
        if self._is_exporting():
            QMessageBox.information(self, "提示", "目前正在剪輯中，請待完成或取消後再切換影片。")
            return
        self.load_video(path)

    # --- Video Loading + Instant Fade-In First-Frame Preview ---
    def load_video(self, file_path: str):
        if not file_path or not os.path.isfile(file_path):
            return

        if self.probe_thread and self.probe_thread.isRunning():
            self.probe_thread.requestInterruption()
            self.probe_thread.quit()
        if self.first_frame_thread and self.first_frame_thread.isRunning():
            self.first_frame_thread.requestInterruption()
            self.first_frame_thread.quit()

        self._segment_preview_active = False
        self._seek_timer.stop()
        self._pending_seek_ms = None

        self.video_path = os.path.normpath(file_path)
        self.video_info = None
        self.segments = []

        self.header_title_label.setText(os.path.basename(self.video_path))
        self.header_title_label.setToolTip(self.video_path)
        self.playlist_panel.set_active_video(self.video_path)

        # Clean reset
        self.poster_preview.set_image(None)
        self.video_stack.setCurrentIndex(0)
        self.timeline.reset()
        self.play_btn.setIcon(icons.get_icon("play", T.ACCENT_TEXT, 20))
        self.preview_rate_combo.setCurrentIndex(0)
        self.media_player.setPlaybackRate(1.0)
        self.current_time_label.setText("00:00:00.000")
        self.duration_label.setText("00:00:00.000")
        self.in_capsule.set_time_text("00:00:00.000")
        self.out_capsule.set_time_text("00:00:00.000")
        self.range_info_label.setText("長度 00:00:00.000")

        self.settings_panel.set_video_loading(self.video_path)
        self.settings_panel.update_segments([])
        self._set_media_controls_enabled(True)

        # Keep player paused cleanly at 0ms while FFmpeg grabs exact frame 0
        self._awaiting_first_frame = False
        self.media_player.stop()
        self.media_player.setSource(QUrl.fromLocalFile(self.video_path))
        self.media_player.pause()
        self.media_player.setPosition(0)

        self.first_frame_thread = FirstFrameThread(self.video_path, self)
        self.first_frame_thread.ready.connect(self._on_first_frame_ready)
        self.first_frame_thread.start()

        self.probe_thread = ProbeThread(self.video_path, self)
        self.probe_thread.finished.connect(self._on_probe_finished)
        self.probe_thread.error.connect(self._on_probe_error)
        self.probe_thread.start()

    def _on_first_frame_ready(self, path: str, img: QImage):
        if not self.video_path or os.path.normcase(path) != os.path.normcase(self.video_path):
            return
        self.poster_preview.set_image(img, fade=True)

    def _switch_to_live_video(self):
        if self.video_stack.currentIndex() != 1:
            self.video_stack.setCurrentIndex(1)

    def _on_probe_finished(self, path: str, info: VideoInfo):
        if not self.video_path or os.path.normcase(path) != os.path.normcase(self.video_path):
            return
        self.video_info = info
        self.settings_panel.set_video_info(info)

        dur_ms = int(round(info.duration * 1000))
        if dur_ms > 0:
            self.timeline.set_duration_ms(dur_ms, reset_range=True)
            self.duration_label.setText(format_time(info.duration, show_ms=True))
            self._sync_range_labels()

        self._update_estimate_and_warnings()

    def _on_probe_error(self, path: str, err_msg: str):
        if not self.video_path or os.path.normcase(path) != os.path.normcase(self.video_path):
            return
        self.settings_panel.set_warning(f"ffprobe 讀取部分資訊失敗：{err_msg}")

    # --- Player & Timeline Sync ---
    def _on_player_duration_changed(self, duration_ms: int):
        if duration_ms <= 0:
            return
        if self.timeline.duration_ms() <= 0:
            self.timeline.set_duration_ms(duration_ms, reset_range=True)
            self.duration_label.setText(format_time(duration_ms / 1000.0, show_ms=True))
            self._sync_range_labels()

    def _on_player_position_changed(self, pos_ms: int):
        if not self.timeline.is_dragging_playhead():
            self.timeline.set_position_ms(pos_ms)
        self.current_time_label.setText(format_time(pos_ms / 1000.0, show_ms=True))

        if self._segment_preview_active and pos_ms >= self.timeline.end_ms():
            self._segment_preview_active = False
            self.media_player.pause()
            self.media_player.setPosition(self.timeline.end_ms())

    def _on_playback_state_changed(self, state: QMediaPlayer.PlaybackState):
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self.play_btn.setIcon(icons.get_icon("pause", T.ACCENT_TEXT, 20))
        else:
            self.play_btn.setIcon(icons.get_icon("play", T.ACCENT_TEXT, 20))
            self._segment_preview_active = False

    def _on_timeline_scrubbed(self, pos_ms: int):
        self._segment_preview_active = False
        self._switch_to_live_video()
        self.current_time_label.setText(format_time(pos_ms / 1000.0, show_ms=True))
        self._pending_seek_ms = pos_ms
        if not self._seek_timer.isActive():
            self._seek_timer.start()

    def _on_timeline_scrub_finished(self, pos_ms: int):
        self._seek_timer.stop()
        self._pending_seek_ms = None
        self._switch_to_live_video()
        self.media_player.setPosition(pos_ms)
        self.current_time_label.setText(format_time(pos_ms / 1000.0, show_ms=True))

    def _flush_pending_seek(self):
        if self._pending_seek_ms is not None:
            self.media_player.setPosition(self._pending_seek_ms)
            self._pending_seek_ms = None

    def _on_range_changed(self, _ms: int):
        self._sync_range_labels()
        self._update_estimate_and_warnings()

    def _sync_range_labels(self):
        start_s = self.timeline.start_ms() / 1000.0
        end_s = self.timeline.end_ms() / 1000.0
        self.in_capsule.set_time_text(format_time(start_s, show_ms=True))
        self.out_capsule.set_time_text(format_time(end_s, show_ms=True))
        self.range_info_label.setText(f"長度 {format_time(max(0.0, end_s - start_s), show_ms=True)}")

    def _apply_timecode_text(self, target: str, text: str):
        parsed = parse_timecode(text)
        if parsed is None:
            self._sync_range_labels()
            return
        ms = int(round(parsed * 1000))
        if target == "start":
            self.timeline.set_start_ms(ms)
            self.seek_to_range("start")
        else:
            self.timeline.set_end_ms(ms)
            self.seek_to_range("end")
        self.setFocus()

    # --- Playback Controls ---
    def toggle_play(self):
        if not self.video_path:
            return
        self._switch_to_live_video()
        self._segment_preview_active = False
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.pause()
        else:
            if self.media_player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
                self.media_player.setPosition(0)
            self._apply_preview_rate()
            self.media_player.play()

    def preview_selected_segment(self):
        if not self.video_path or self.timeline.end_ms() <= self.timeline.start_ms():
            return
        self._switch_to_live_video()
        self._segment_preview_active = True
        self.media_player.setPosition(self.timeline.start_ms())
        self._apply_preview_rate()
        self.media_player.play()

    def _apply_preview_rate(self):
        txt = self.preview_rate_combo.currentText().replace("x", "")
        try:
            self.media_player.setPlaybackRate(float(txt))
        except ValueError:
            self.media_player.setPlaybackRate(1.0)

    def _step_ms(self) -> int:
        try:
            raw = self.step_combo.currentText().replace("s", "").replace("秒", "").strip()
            return int(round(float(raw) * 1000))
        except Exception:
            return 500

    def _nudge_ms(self, delta_ms: int):
        if not self.video_path:
            return
        self._switch_to_live_video()
        dur = self.timeline.duration_ms() or self.media_player.duration()
        cur = self.media_player.position()
        new_pos = max(0, min(cur + delta_ms, max(0, dur)))
        self.media_player.setPosition(new_pos)
        self.timeline.set_position_ms(new_pos)
        self.current_time_label.setText(format_time(new_pos / 1000.0, show_ms=True))
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.pause()

    def step_video(self, direction: str):
        delta = self._step_ms() if direction == "fwd" else -self._step_ms()
        self._nudge_ms(delta)

    def step_frame(self, direction: int):
        fps = self.video_info.fps if (self.video_info and self.video_info.fps > 0) else 30.0
        frame_ms = max(1, int(round(1000.0 / fps)))
        self._nudge_ms(frame_ms * (1 if direction >= 0 else -1))

    def adjust_range_time(self, target: str, direction: str):
        delta = self._step_ms() if direction == "fwd" else -self._step_ms()
        if target == "start":
            self.timeline.set_start_ms(self.timeline.start_ms() + delta)
        else:
            self.timeline.set_end_ms(self.timeline.end_ms() + delta)
        self.seek_to_range(target)

    def set_from_current(self, target: str):
        if not self.video_path:
            return
        pos = self.media_player.position()
        if target == "start":
            if pos > self.timeline.end_ms():
                self.timeline.set_range_ms(pos, self.timeline.duration_ms())
            else:
                self.timeline.set_start_ms(pos)
        else:
            if pos < self.timeline.start_ms():
                self.timeline.set_range_ms(0, pos)
            else:
                self.timeline.set_end_ms(pos)

    def seek_to_range(self, point: str):
        if not self.video_path:
            return
        self._switch_to_live_video()
        val = self.timeline.start_ms() if point == "start" else self.timeline.end_ms()
        self.media_player.setPosition(val)
        self.timeline.set_position_ms(val)
        self.current_time_label.setText(format_time(val / 1000.0, show_ms=True))

    # --- Volume & Mute ---
    def _refresh_mute_icon(self):
        muted = self._is_muted or self.volume_slider.value() == 0
        self.mute_btn.setIcon(
            icons.get_icon("volume_mute" if muted else "volume_on", T.TEXT_SECONDARY, 16)
        )

    def _on_volume_changed(self, value: int):
        self.audio_output.setVolume(value / 100.0)
        self._refresh_mute_icon()

    def toggle_mute(self):
        self._is_muted = not self._is_muted
        self.audio_output.setMuted(self._is_muted)
        self._refresh_mute_icon()

    # --- Multi-Segment Management ---
    def add_current_segment(self):
        if not self.video_path:
            return
        s = self.timeline.start_ms() / 1000.0
        e = self.timeline.end_ms() / 1000.0
        if e <= s:
            QMessageBox.warning(self, "提示", "目前區間長度必須大於 0。")
            return
        self.segments.append(CutSegment(start=s, end=e))
        self._sync_segments_ui()

    def remove_segment(self, idx: int):
        if 0 <= idx < len(self.segments):
            self.segments.pop(idx)
            self._sync_segments_ui()

    def clear_segments(self):
        self.segments.clear()
        self._sync_segments_ui()

    def jump_to_segment(self, idx: int):
        if 0 <= idx < len(self.segments):
            seg = self.segments[idx]
            self.timeline.set_range_ms(int(round(seg.start * 1000)), int(round(seg.end * 1000)))
            self.seek_to_range("start")

    def _sync_segments_ui(self):
        self.settings_panel.update_segments(self.segments)
        self.timeline.set_saved_segments(
            [(int(round(s.start * 1000)), int(round(s.end * 1000))) for s in self.segments]
        )
        self._update_estimate_and_warnings()

    # --- Permanent Delete (Locked while exporting) ---
    def delete_current_video(self):
        if not self.video_path or not os.path.exists(self.video_path):
            return
        if self._is_exporting():
            QMessageBox.warning(self, "已鎖定", "正在進行剪輯，完成前無法刪除原始影片。")
            return

        target_path = self.video_path
        reply = QMessageBox.question(
            self,
            "確認永久刪除",
            f"確定要永久刪除此影片檔案嗎？此操作無法復原。\n\n{target_path}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self.media_player.stop()
        self.media_player.setSource(QUrl())
        QApplication.processEvents()

        last_err: Optional[Exception] = None
        deleted = False
        for _ in range(6):
            try:
                os.remove(target_path)
                deleted = True
                break
            except PermissionError as exc:
                last_err = exc
                QApplication.processEvents()
                time.sleep(0.1)
            except Exception as exc:
                last_err = exc
                break

        if not deleted:
            QMessageBox.critical(
                self, "刪除失敗", f"刪除檔案時發生錯誤：\n{last_err}\n\n可能檔案仍被其他程式佔用。"
            )
            return

        next_video = self.playlist_panel.remove_video_path(target_path)
        self._reset_after_unload()
        if next_video and os.path.isfile(next_video):
            self.load_video(next_video)

    def _reset_after_unload(self):
        self.video_path = None
        self.video_info = None
        self.segments = []
        self.poster_preview.set_image(None)
        self.video_stack.setCurrentIndex(0)
        self.header_title_label.setText("拖放影片或開啟資料夾開始剪輯")
        self.header_title_label.setToolTip("")
        self.timeline.reset()
        self.play_btn.setIcon(icons.get_icon("play", T.ACCENT_TEXT, 20))
        self.current_time_label.setText("00:00:00.000")
        self.duration_label.setText("00:00:00.000")
        self.in_capsule.set_time_text("00:00:00.000")
        self.out_capsule.set_time_text("00:00:00.000")
        self.range_info_label.setText("長度 00:00:00.000")
        self._set_media_controls_enabled(False)
        self.settings_panel.reset_video_info()

    # --- GPU Detection ---
    def start_gpu_check(self, silent: bool = False):
        if self.gpu_checker and self.gpu_checker.isRunning():
            return
        self.settings_panel.detect_btn.setEnabled(False)
        self.settings_panel.detect_btn.setToolTip("硬體檢測中...")
        self.gpu_checker = GPUCheckThread(silent=silent, parent=self)
        self.gpu_checker.finished.connect(self._on_gpu_check_finished)
        self.gpu_checker.start()

    def _on_gpu_check_finished(self, result: GPUCheckResult):
        silent = self.gpu_checker.silent if self.gpu_checker else False
        self.gpu_result = result
        self.settings_panel.detect_btn.setEnabled(True)
        self.settings_panel.detect_btn.setToolTip("檢測硬體加速支援")
        self.settings.setValue("gpu_detected_once", True)

        idx = self.settings_panel.gpu_combo.findText(result.recommended_vendor)
        if idx >= 0:
            self.settings_panel.gpu_combo.setCurrentIndex(idx)

        if not silent:
            msg = QMessageBox(self)
            msg.setWindowTitle("硬體加速檢測報告")
            msg.setText(result.report)
            msg.setStyleSheet(DARK_STYLESHEET)
            msg.exec()

        self._update_estimate_and_warnings()

    # --- Estimate & Warnings ---
    def _active_segments_for_export(self) -> List[CutSegment]:
        if self.segments:
            return list(self.segments)
        s = self.timeline.start_ms() / 1000.0
        e = self.timeline.end_ms() / 1000.0
        if e > s:
            return [CutSegment(start=s, end=e)]
        return []

    def _update_estimate_and_warnings(self):
        if not self.video_path or not self.video_info:
            return

        sp = self.settings_panel
        segs = self._active_segments_for_export()
        total_dur = sum(s.duration for s in segs)
        mode = "copy" if sp.copy_mode_radio.isChecked() else "compress"
        bitrate = sp.bitrate_spin.value() if (mode == "compress" and sp.bitrate_check.isChecked()) else None

        size_mb, tag = estimate_file_size_mb(
            video_info=self.video_info,
            total_cut_duration=total_dur,
            mode=mode,
            quality=sp.quality_spin.value(),
            bitrate_kbps=bitrate,
            resolution=sp.resolution_combo.currentText(),
            speed=sp.speed_spin.value(),
            keep_hdr=sp.hdr_check.isChecked(),
            keep_all_audio=sp.keep_all_audio_check.isChecked(),
        )
        if total_dur <= 0:
            sp.size_estimate_label.setText("預估大小  0 MB")
        elif tag:
            sp.size_estimate_label.setText(f"預估大小  {size_mb:.1f} MB · {tag}")
        else:
            sp.size_estimate_label.setText("預估大小  -")

        warn: Optional[str] = None
        if mode == "copy":
            warn = check_copy_compatibility_warning(self.video_info, sp.format_combo.currentText())
        else:
            if sp.hdr_check.isChecked() and not self.video_info.is_hdr:
                warn = "來源影片為 SDR，勾選「保留 HDR」可能導致色彩偏灰或亮度異常。"
            elif (
                sp.hdr_check.isChecked()
                and self.gpu_result
                and sp.gpu_combo.currentText() != "CPU"
                and sp.gpu_combo.currentText() not in self.gpu_result.hevc10_vendors
            ):
                warn = f"{sp.gpu_combo.currentText()} 可能不支援 10-bit HEVC 硬編，建議切換為 CPU。"
        sp.set_warning(warn)

    # --- Video Processing ---
    def _is_exporting(self) -> bool:
        return bool(self.processor and self.processor.isRunning())

    def process_video(self):
        if not self.video_path or self._is_exporting():
            return

        segs = self._active_segments_for_export()
        if not segs:
            QMessageBox.warning(self, "提示", "開始時間必須小於結束時間。")
            return

        sp = self.settings_panel
        output_format = sp.format_combo.currentText()
        default_path = build_default_cut_path(
            self.video_path,
            output_format,
            output_dir=sp.fixed_output_dir() if sp.quick_export_check.isChecked() else None,
        )

        if sp.quick_export_check.isChecked():
            output_path = default_path
        else:
            chosen, _ = QFileDialog.getSaveFileName(
                self,
                "儲存影片",
                default_path,
                f"{output_format.upper()} 檔案 (*.{output_format})",
                options=QFileDialog.Option.DontConfirmOverwrite,
            )
            if not chosen:
                return
            output_path = unique_output_path(chosen, expected_ext=output_format)

        mode = "copy" if sp.copy_mode_radio.isChecked() else "compress"
        config = ExportConfig(
            input_path=self.video_path,
            output_path=output_path,
            segments=segs,
            mode=mode,
            quality=sp.quality_spin.value(),
            fps=sp.fps_spin.value() if (mode == "compress" and sp.fps_check.isChecked()) else None,
            bitrate_kbps=sp.bitrate_spin.value() if (mode == "compress" and sp.bitrate_check.isChecked()) else None,
            output_format=output_format,
            resolution=sp.resolution_combo.currentText() if mode == "compress" else "原始",
            gpu_vendor=sp.gpu_combo.currentText() if mode == "compress" else "CPU",
            speed=sp.speed_spin.value() if mode == "compress" else 1.0,
            keep_hdr=sp.hdr_check.isChecked() if mode == "compress" else False,
            keep_all_audio=sp.keep_all_audio_check.isChecked(),
            merge_segments=sp.radio_merge.isChecked(),
            video_info=self.video_info,
        )

        sp.set_export_running(True)

        self.processor = VideoProcessor(config, self)
        self.processor.progress_detail.connect(sp.set_progress)
        self.processor.finished.connect(self._on_process_finished)
        self.processor.start()

    def cancel_processing(self):
        if self.processor and self.processor.isRunning():
            self.settings_panel.cancel_btn.setEnabled(False)
            self.settings_panel.progress_status_label.setText("正在取消並清理暫存檔...")
            self.processor.stop()

    def _on_process_finished(self, success: bool, message: str, error_detail: str, output_paths: list):
        self.settings_panel.cancel_btn.setEnabled(True)
        self.settings_panel.set_export_running(False)

        if success and output_paths:
            first_out = output_paths[0]
            if self.playlist_panel.current_folder() and os.path.normcase(
                os.path.dirname(first_out)
            ) == os.path.normcase(self.playlist_panel.current_folder()):
                self.playlist_panel.refresh_folder()

            box = QMessageBox(self)
            box.setStyleSheet(DARK_STYLESHEET)
            box.setIcon(QMessageBox.Icon.Information)
            box.setWindowTitle("剪輯完成")
            paths_preview = "\n".join(output_paths[:5])
            if len(output_paths) > 5:
                paths_preview += f"\n...（共 {len(output_paths)} 個檔案）"
            box.setText(f"{message}\n\n輸出檔案：\n{paths_preview}")
            btn_open_dir = box.addButton("打開所在資料夾", QMessageBox.ButtonRole.ActionRole)
            btn_play_out = box.addButton("直接播放", QMessageBox.ButtonRole.ActionRole)
            box.addButton("完成", QMessageBox.ButtonRole.AcceptRole)
            box.exec()

            clicked = box.clickedButton()
            if clicked == btn_open_dir:
                self._reveal_in_explorer(first_out)
            elif clicked == btn_play_out:
                self._open_with_default_app(first_out)
        else:
            box = QMessageBox(self)
            box.setStyleSheet(DARK_STYLESHEET)
            box.setIcon(QMessageBox.Icon.Warning if "取消" in message else QMessageBox.Icon.Critical)
            box.setWindowTitle("已取消" if "取消" in message else "剪輯失敗")
            box.setText(message)
            if error_detail:
                box.setDetailedText(error_detail)
            box.exec()

    @staticmethod
    def _reveal_in_explorer(path: str):
        norm = os.path.normpath(path)
        if os.name == "nt":
            subprocess.Popen(["explorer", "/select,", norm])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", norm])
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(norm)])

    @staticmethod
    def _open_with_default_app(path: str):
        norm = os.path.normpath(path)
        if os.name == "nt":
            os.startfile(norm)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", norm])
        else:
            subprocess.Popen(["xdg-open", norm])

    # --- Settings Persistence ---
    def _save_settings(self):
        sp = self.settings_panel
        self.settings.setValue("gpu_vendor", sp.gpu_combo.currentText())
        self.settings.setValue("mode", "copy" if sp.copy_mode_radio.isChecked() else "compress")
        self.settings.setValue("format", sp.format_combo.currentText())
        self.settings.setValue("quality", sp.quality_spin.value())
        self.settings.setValue("resolution", sp.resolution_combo.currentText())
        self.settings.setValue("keep_all_audio", sp.keep_all_audio_check.isChecked())
        self.settings.setValue("quick_export", sp.quick_export_check.isChecked())
        self.settings.setValue("fixed_output_dir", sp.fixed_output_dir())
        self.settings.setValue("step_index", self.step_combo.currentIndex())
        self.settings.setValue("volume", self.volume_slider.value())
        self.settings.setValue("muted", self._is_muted)
        self.settings.setValue("splitter_sizes", self.splitter.sizes())

    def _restore_settings(self):
        sp = self.settings_panel
        gpu = self.settings.value("gpu_vendor", "CPU", type=str)
        idx = sp.gpu_combo.findText(gpu)
        if idx >= 0:
            sp.gpu_combo.setCurrentIndex(idx)

        mode = self.settings.value("mode", "copy", type=str)
        if mode == "compress":
            sp.compress_mode_radio.setChecked(True)
        else:
            sp.copy_mode_radio.setChecked(True)

        fmt = self.settings.value("format", "mp4", type=str)
        fidx = sp.format_combo.findText(fmt)
        if fidx >= 0:
            sp.format_combo.setCurrentIndex(fidx)

        sp.quality_spin.setValue(self.settings.value("quality", 23, type=int))
        res = self.settings.value("resolution", "原始", type=str)
        ridx = sp.resolution_combo.findText(res)
        if ridx >= 0:
            sp.resolution_combo.setCurrentIndex(ridx)

        sp.keep_all_audio_check.setChecked(self.settings.value("keep_all_audio", True, type=bool))
        sp.set_fixed_output_dir(self.settings.value("fixed_output_dir", "", type=str))
        sp.quick_export_check.setChecked(self.settings.value("quick_export", False, type=bool))

        step_idx = self.settings.value("step_index", 2, type=int)
        if 0 <= step_idx < self.step_combo.count():
            self.step_combo.setCurrentIndex(step_idx)

        vol = self.settings.value("volume", 80, type=int)
        self.volume_slider.setValue(max(0, min(100, vol)))
        self._is_muted = self.settings.value("muted", False, type=bool)
        self.audio_output.setMuted(self._is_muted)
        self._refresh_mute_icon()

        sizes = self.settings.value("splitter_sizes")
        if isinstance(sizes, list) and len(sizes) == 3:
            try:
                int_sizes = [int(x) for x in sizes]
                if sum(int_sizes) > 300:
                    self.splitter.setSizes(int_sizes)
            except (TypeError, ValueError):
                pass

    # --- Safe Window Close & Thread Cleanup ---
    def closeEvent(self, event):
        if self._is_exporting():
            reply = QMessageBox.question(
                self,
                "確認關閉",
                "影片正在剪輯中，關閉視窗將中止剪輯並清理未完成檔案。確定要關閉嗎？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.processor.stop()
            self.processor.wait(3000)

        self._save_settings()
        self.playlist_panel.stop_background_tasks()

        for thr in (self.probe_thread, self.first_frame_thread, self.gpu_checker):
            if thr and thr.isRunning():
                thr.requestInterruption()
                thr.wait(1500)

        self.media_player.stop()
        super().closeEvent(event)
