import os
from typing import List, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.ffmpeg_builder import CutSegment
from core.probe import VideoInfo
from core.utils import format_file_size, format_time
from ui import icons, theme as T
from ui.widgets import CollapsibleSection, SegmentedControl, ToggleSwitch


class SettingsPanel(QFrame):
    """
    Right inspector panel with progressive disclosure:
    - Compact file summary + subtle top-right ghost Trash button (locked during export)
    - Collapsible multi-segment section (single '+ 加入目前區間' button when empty)
    - Segmented control ('無損剪輯' | '進階轉檔') with 160ms animated reveal of advanced 2-col grid
    - ToggleSwitches for HDR / Keep All Audio / Quick Export
    - Sticky bottom export button replaced in-place by progress + Cancel during export
    """

    deleteRequested = pyqtSignal()
    gpuCheckRequested = pyqtSignal()
    exportRequested = pyqtSignal()
    cancelRequested = pyqtSignal()
    settingsChanged = pyqtSignal()

    addSegmentRequested = pyqtSignal()
    removeSegmentRequested = pyqtSignal(int)
    clearSegmentsRequested = pyqtSignal()
    segmentSelected = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SidePanel")
        self.setMinimumWidth(320)
        self.setMaximumWidth(420)
        self._fixed_output_dir: str = ""
        self._export_running: bool = False
        self._has_video: bool = False
        self._build_ui()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 4, 4)
        layout.setSpacing(16)

        # --- 1. File Info Summary Card (with top-right ghost Trash icon) ---
        file_section = QVBoxLayout()
        file_section.setSpacing(8)

        sec1_hdr = QHBoxLayout()
        lbl_sec1 = QLabel("檔案資訊")
        lbl_sec1.setObjectName("SectionTitle")
        sec1_hdr.addWidget(lbl_sec1)
        sec1_hdr.addStretch()

        self.lbl_hdr_badge = QLabel("SDR")
        self.lbl_hdr_badge.setObjectName("BadgeSdr")
        self.lbl_hdr_badge.setVisible(False)
        sec1_hdr.addWidget(self.lbl_hdr_badge)

        # Ghost delete icon button: gray at rest, turns red on hover, locked during export
        self.delete_file_btn = QPushButton()
        self.delete_file_btn.setObjectName("DeleteBtn")
        self.delete_file_btn.setFixedSize(28, 28)
        self.delete_file_btn.setIcon(icons.get_icon("trash", T.TEXT_SECONDARY, 15))
        self.delete_file_btn.setToolTip("永久刪除當前影片")
        self.delete_file_btn.setVisible(False)
        self.delete_file_btn.clicked.connect(self.deleteRequested.emit)
        sec1_hdr.addWidget(self.delete_file_btn)
        file_section.addLayout(sec1_hdr)

        info_card = QFrame()
        info_card.setObjectName("SurfaceCard")
        ic_lay = QVBoxLayout(info_card)
        ic_lay.setContentsMargins(12, 10, 12, 10)
        ic_lay.setSpacing(4)

        self.lbl_filename = QLabel("尚未載入影片")
        self.lbl_filename.setObjectName("PrimaryTitle")
        self.lbl_filename.setWordWrap(True)
        ic_lay.addWidget(self.lbl_filename)

        self.lbl_meta_summary = QLabel("選擇或拖放影片以檢視詳細資訊")
        self.lbl_meta_summary.setObjectName("SecondaryText")
        self.lbl_meta_summary.setWordWrap(True)
        ic_lay.addWidget(self.lbl_meta_summary)

        file_section.addWidget(info_card)
        layout.addLayout(file_section)

        # --- 2. Progressive Multi-Segment Section ---
        seg_section = QVBoxLayout()
        seg_section.setSpacing(8)

        seg_hdr = QHBoxLayout()
        lbl_seg = QLabel("多片段剪輯")
        lbl_seg.setObjectName("SectionTitle")
        seg_hdr.addWidget(lbl_seg)
        seg_hdr.addStretch()
        self.seg_count_label = QLabel("")
        self.seg_count_label.setObjectName("SecondaryText")
        seg_hdr.addWidget(self.seg_count_label)
        seg_section.addLayout(seg_hdr)

        add_row = QHBoxLayout()
        add_row.setSpacing(6)
        self.btn_add_seg = QPushButton(" 加入目前區間")
        self.btn_add_seg.setObjectName("SecondaryBtn")
        self.btn_add_seg.setIcon(icons.get_icon("plus", T.TEXT_PRIMARY, 14))
        self.btn_add_seg.setFixedHeight(32)
        self.btn_add_seg.setEnabled(False)
        self.btn_add_seg.clicked.connect(self.addSegmentRequested.emit)
        add_row.addWidget(self.btn_add_seg, 1)

        self.btn_remove_seg = QPushButton()
        self.btn_remove_seg.setObjectName("IconBtn")
        self.btn_remove_seg.setFixedSize(32, 32)
        self.btn_remove_seg.setIcon(icons.get_icon("close", T.TEXT_SECONDARY, 14))
        self.btn_remove_seg.setToolTip("移除選中片段")
        self.btn_remove_seg.setVisible(False)
        self.btn_remove_seg.clicked.connect(self._emit_remove_segment)
        add_row.addWidget(self.btn_remove_seg)

        self.btn_clear_seg = QPushButton("清空")
        self.btn_clear_seg.setObjectName("SecondaryBtn")
        self.btn_clear_seg.setFixedHeight(32)
        self.btn_clear_seg.setVisible(False)
        self.btn_clear_seg.clicked.connect(self.clearSegmentsRequested.emit)
        add_row.addWidget(self.btn_clear_seg)
        seg_section.addLayout(add_row)

        # Expanded container shown ONLY when segments exist
        self.seg_body = QWidget()
        sb_lay = QVBoxLayout(self.seg_body)
        sb_lay.setContentsMargins(0, 0, 0, 0)
        sb_lay.setSpacing(8)

        self.segment_list = QListWidget()
        self.segment_list.setObjectName("SegmentList")
        self.segment_list.setMaximumHeight(104)
        self.segment_list.itemClicked.connect(self._on_segment_clicked)
        sb_lay.addWidget(self.segment_list)

        self.merge_segmented = SegmentedControl(["批次分別匯出", "合併為單一影片"])
        self.radio_separate, self.radio_merge = self.merge_segmented.buttons
        self.merge_segmented.setVisible(False)
        sb_lay.addWidget(self.merge_segmented)

        self.seg_body.setVisible(False)
        seg_section.addWidget(self.seg_body)
        layout.addLayout(seg_section)

        # --- 3. Output Settings (Progressive Disclosure) ---
        out_section = QVBoxLayout()
        out_section.setSpacing(12)

        lbl_out = QLabel("輸出設定")
        lbl_out.setObjectName("SectionTitle")
        out_section.addWidget(lbl_out)

        # Segmented Control replacing RadioButtons (API-compatible .copy_mode_radio / .compress_mode_radio)
        self.mode_segmented = SegmentedControl(["無損剪輯", "進階轉檔"])
        self.copy_mode_radio, self.compress_mode_radio = self.mode_segmented.buttons
        out_section.addWidget(self.mode_segmented)

        # Advanced settings (2-column grid with top-aligned labels), smoothly collapsed in copy mode!
        adv_content = QFrame()
        adv_content.setObjectName("SurfaceCard")
        adv_grid = QGridLayout(adv_content)
        adv_grid.setContentsMargins(10, 10, 10, 10)
        adv_grid.setHorizontalSpacing(8)
        adv_grid.setVerticalSpacing(10)
        adv_grid.setColumnStretch(0, 1)
        adv_grid.setColumnStretch(1, 1)

        def _field_box(title: str, widget: QWidget) -> QWidget:
            box = QWidget()
            v = QVBoxLayout(box)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(4)
            lbl = QLabel(title)
            lbl.setObjectName("FieldLabel")
            v.addWidget(lbl)
            v.addWidget(widget)
            return box

        # Row 0 Col 0: GPU + inline Detect icon button
        gpu_wrap = QWidget()
        gpu_h = QHBoxLayout(gpu_wrap)
        gpu_h.setContentsMargins(0, 0, 0, 0)
        gpu_h.setSpacing(4)
        self.gpu_combo = QComboBox()
        self.gpu_combo.addItems(["CPU", "NVIDIA", "AMD", "Intel"])
        gpu_h.addWidget(self.gpu_combo, 1)

        self.detect_btn = QPushButton()
        self.detect_btn.setObjectName("IconBtn")
        self.detect_btn.setFixedSize(28, 28)
        self.detect_btn.setIcon(icons.get_icon("cpu", T.ACCENT, 15))
        self.detect_btn.setToolTip("檢測硬體加速支援")
        self.detect_btn.clicked.connect(self.gpuCheckRequested.emit)
        gpu_h.addWidget(self.detect_btn)
        adv_grid.addWidget(_field_box("硬體加速", gpu_wrap), 0, 0)

        # Row 0 Col 1: Speed
        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(0.25, 4.0)
        self.speed_spin.setSingleStep(0.1)
        self.speed_spin.setValue(1.0)
        self.speed_spin.setSuffix("x")
        adv_grid.addWidget(_field_box("輸出倍速", self.speed_spin), 0, 1)

        # Row 1 Col 0: Resolution
        self.resolution_combo = QComboBox()
        self.resolution_combo.addItems(["原始", "4K", "2K", "1080p", "720p"])
        adv_grid.addWidget(_field_box("解析度", self.resolution_combo), 1, 0)

        # Row 1 Col 1: CRF Quality
        self.quality_spin = QSpinBox()
        self.quality_spin.setRange(0, 51)
        self.quality_spin.setValue(23)
        self.quality_spin.setToolTip("數值越小畫質越好（0 = 無損）")
        adv_grid.addWidget(_field_box("畫質 CRF (0 無損)", self.quality_spin), 1, 1)

        # Row 2 Col 0: Custom FPS
        fps_wrap = QWidget()
        fps_h = QHBoxLayout(fps_wrap)
        fps_h.setContentsMargins(0, 0, 0, 0)
        fps_h.setSpacing(6)
        self.fps_check = ToggleSwitch()
        self.fps_check.setToolTip("啟用自訂幀率")
        self.fps_spin = QSpinBox()
        self.fps_spin.setRange(1, 240)
        self.fps_spin.setValue(60)
        self.fps_spin.setMinimumWidth(56)
        self.fps_spin.setEnabled(False)
        self.fps_check.toggled.connect(lambda c: self.fps_spin.setEnabled(c and self.compress_mode_radio.isChecked()))
        fps_h.addWidget(self.fps_check)
        fps_h.addWidget(self.fps_spin, 1)
        adv_grid.addWidget(_field_box("自訂幀率 (FPS)", fps_wrap), 2, 0)

        # Row 2 Col 1: Bitrate Cap
        br_wrap = QWidget()
        br_h = QHBoxLayout(br_wrap)
        br_h.setContentsMargins(0, 0, 0, 0)
        br_h.setSpacing(6)
        self.bitrate_check = ToggleSwitch()
        self.bitrate_check.setToolTip("啟用影像碼率限制")
        self.bitrate_spin = QSpinBox()
        self.bitrate_spin.setRange(500, 500000)
        self.bitrate_spin.setValue(10000)
        self.bitrate_spin.setMinimumWidth(64)
        self.bitrate_spin.setEnabled(False)
        self.bitrate_check.toggled.connect(
            lambda c: self.bitrate_spin.setEnabled(c and self.compress_mode_radio.isChecked())
        )
        br_h.addWidget(self.bitrate_check)
        br_h.addWidget(self.bitrate_spin, 1)
        adv_grid.addWidget(_field_box("碼率上限 (kbps)", br_wrap), 2, 1)

        # Row 3 (span 2): HDR ToggleSwitch
        self.hdr_check = ToggleSwitch("保留 HDR (10-bit HEVC)")
        adv_grid.addWidget(self.hdr_check, 3, 0, 1, 2)

        self.advanced_collapsible = CollapsibleSection(adv_content, expanded=False)
        out_section.addWidget(self.advanced_collapsible)

        # Always-visible shared settings: Format + Output Folder (2-column)
        shared_grid = QGridLayout()
        shared_grid.setHorizontalSpacing(10)
        shared_grid.setVerticalSpacing(6)
        shared_grid.setColumnStretch(0, 1)
        shared_grid.setColumnStretch(1, 2)

        self.format_combo = QComboBox()
        self.format_combo.addItems(["mp4", "mkv", "mov", "avi"])
        shared_grid.addWidget(_field_box("輸出格式", self.format_combo), 0, 0)

        self.btn_choose_out_dir = QPushButton(" 同原始資料夾")
        self.btn_choose_out_dir.setObjectName("SecondaryBtn")
        self.btn_choose_out_dir.setIcon(icons.get_icon("folder", T.TEXT_SECONDARY, 14))
        self.btn_choose_out_dir.setFixedHeight(30)
        self.btn_choose_out_dir.clicked.connect(self._choose_output_dir)
        shared_grid.addWidget(_field_box("輸出位置", self.btn_choose_out_dir), 0, 1)
        out_section.addLayout(shared_grid)

        # Clean ToggleSwitches for Audio & Quick Export
        self.keep_all_audio_check = ToggleSwitch("保留全部音軌")
        self.keep_all_audio_check.setChecked(True)
        self.keep_all_audio_check.setToolTip("保留遊戲音軌與麥克風等多音軌")
        out_section.addWidget(self.keep_all_audio_check)

        self.quick_export_check = ToggleSwitch("一鍵快出（免跳存檔視窗）")
        self.quick_export_check.setToolTip("開啟後直接輸出至指定目錄並自動防重名")
        out_section.addWidget(self.quick_export_check)

        layout.addLayout(out_section)
        layout.addStretch()

        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        # --- 4. Sticky Bottom Export Area (in-place progress swap) ---
        bottom = QVBoxLayout()
        bottom.setContentsMargins(0, 4, 0, 0)
        bottom.setSpacing(8)

        self.warn_label = QLabel("")
        self.warn_label.setObjectName("WarnLabel")
        self.warn_label.setWordWrap(True)
        self.warn_label.setVisible(False)
        bottom.addWidget(self.warn_label)

        self.size_estimate_label = QLabel("預估大小  -")
        self.size_estimate_label.setObjectName("EstimateLabel")
        self.size_estimate_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bottom.addWidget(self.size_estimate_label)

        self.export_stack = QStackedWidget()
        self.export_stack.setFixedHeight(44)

        # Page 0: Primary Export Button
        self.process_btn = QPushButton(" 開始剪輯")
        self.process_btn.setObjectName("ExportBtn")
        self.process_btn.setIcon(icons.get_icon("scissors", T.ACCENT_TEXT, 16))
        self.process_btn.setFixedHeight(44)
        self.process_btn.setEnabled(False)
        self.process_btn.clicked.connect(self.exportRequested.emit)
        self.export_stack.addWidget(self.process_btn)

        # Page 1: In-place Progress + Cancel Button
        prog_page = QWidget()
        p_lay = QHBoxLayout(prog_page)
        p_lay.setContentsMargins(0, 0, 0, 0)
        p_lay.setSpacing(8)

        prog_col = QVBoxLayout()
        prog_col.setContentsMargins(0, 0, 0, 0)
        prog_col.setSpacing(3)
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(22)
        prog_col.addWidget(self.progress_bar)

        self.progress_status_label = QLabel("準備中...")
        self.progress_status_label.setObjectName("SecondaryText")
        self.progress_status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        prog_col.addWidget(self.progress_status_label)
        p_lay.addLayout(prog_col, 1)

        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setObjectName("CancelBtn")
        self.cancel_btn.setFixedSize(64, 44)
        self.cancel_btn.clicked.connect(self.cancelRequested.emit)
        p_lay.addWidget(self.cancel_btn)

        self.export_stack.addWidget(prog_page)
        self.export_stack.setCurrentIndex(0)
        bottom.addWidget(self.export_stack)

        outer.addLayout(bottom)

        # Wire signals
        self.copy_mode_radio.toggled.connect(self._on_mode_toggled)
        for sig in (
            self.gpu_combo.currentIndexChanged,
            self.speed_spin.valueChanged,
            self.resolution_combo.currentIndexChanged,
            self.quality_spin.valueChanged,
            self.hdr_check.toggled,
            self.fps_check.toggled,
            self.fps_spin.valueChanged,
            self.bitrate_check.toggled,
            self.bitrate_spin.valueChanged,
            self.format_combo.currentIndexChanged,
            self.keep_all_audio_check.toggled,
            self.quick_export_check.toggled,
        ):
            sig.connect(self.settingsChanged.emit)

        self._on_mode_toggled(animate=False)

    def _on_mode_toggled(self, _checked: bool = False, animate: bool = True):
        adv = self.compress_mode_radio.isChecked()
        self.advanced_collapsible.set_expanded(adv, animate=animate)
        self.fps_spin.setEnabled(adv and self.fps_check.isChecked())
        self.bitrate_spin.setEnabled(adv and self.bitrate_check.isChecked())
        self.settingsChanged.emit()

    def _choose_output_dir(self):
        folder = QFileDialog.getExistingDirectory(self, "選擇固定輸出資料夾", self._fixed_output_dir)
        if folder:
            self.set_fixed_output_dir(folder)
            self.quick_export_check.setChecked(True)
            self.settingsChanged.emit()

    def set_fixed_output_dir(self, folder: str):
        self._fixed_output_dir = folder if (folder and os.path.isdir(folder)) else ""
        if self._fixed_output_dir:
            short = os.path.basename(self._fixed_output_dir) or self._fixed_output_dir
            self.btn_choose_out_dir.setText(f" {short}")
            self.btn_choose_out_dir.setToolTip(self._fixed_output_dir)
        else:
            self.btn_choose_out_dir.setText(" 同原始資料夾")
            self.btn_choose_out_dir.setToolTip("預設儲存於原始影片所在資料夾")

    def fixed_output_dir(self) -> str:
        return self._fixed_output_dir

    # --- Public State API ---
    def set_video_loading(self, file_path: str):
        self._has_video = True
        self.lbl_filename.setText(os.path.basename(file_path))
        self.lbl_filename.setToolTip(file_path)
        self.lbl_meta_summary.setText("讀取影片資訊中...")
        self.lbl_hdr_badge.setVisible(False)
        self.delete_file_btn.setVisible(True)
        self.delete_file_btn.setEnabled(not self._export_running)
        self.btn_add_seg.setEnabled(not self._export_running)
        self.process_btn.setEnabled(not self._export_running)

    def set_video_info(self, info: VideoInfo):
        self._has_video = True
        self.lbl_filename.setText(os.path.basename(info.path))
        self.lbl_filename.setToolTip(info.path)

        parts: List[str] = []
        if info.width and info.height:
            parts.append(f"{info.width}×{info.height}")
        if info.fps > 0:
            fps_str = f"{info.fps:.0f}" if abs(info.fps - round(info.fps)) < 0.05 else f"{info.fps:.2f}"
            parts.append(f"{fps_str} fps")
        if info.video_codec:
            parts.append(info.video_codec.upper())
        if info.file_size_bytes > 0:
            parts.append(format_file_size(info.file_size_bytes))
        a_cnt = len(info.audio_streams)
        parts.append(f"{a_cnt} 音軌" if a_cnt > 0 else "無音軌")
        if info.bitrate_kbps > 0:
            parts.append(f"{info.bitrate_kbps:.0f} kbps")

        self.lbl_meta_summary.setText(" · ".join(parts))

        self.lbl_hdr_badge.setText(info.hdr_format)
        self.lbl_hdr_badge.setObjectName("BadgeHdr" if info.is_hdr else "BadgeSdr")
        self.lbl_hdr_badge.style().unpolish(self.lbl_hdr_badge)
        self.lbl_hdr_badge.style().polish(self.lbl_hdr_badge)
        self.lbl_hdr_badge.setVisible(True)

        self.delete_file_btn.setVisible(True)
        self.delete_file_btn.setEnabled(not self._export_running)

    def reset_video_info(self):
        self._has_video = False
        self.lbl_filename.setText("尚未載入影片")
        self.lbl_filename.setToolTip("")
        self.lbl_meta_summary.setText("選擇或拖放影片以檢視詳細資訊")
        self.lbl_hdr_badge.setVisible(False)
        self.delete_file_btn.setVisible(False)
        self.btn_add_seg.setEnabled(False)
        self.process_btn.setEnabled(False)
        self.size_estimate_label.setText("預估大小  -")
        self.set_warning(None)
        self.update_segments([])

    def set_export_running(self, running: bool):
        """Swap export button to in-place progress bar and lock delete button."""
        self._export_running = running
        self.process_btn.setEnabled((not running) and self._has_video)
        self.export_stack.setCurrentIndex(1 if running else 0)

        self.delete_file_btn.setEnabled((not running) and self._has_video)
        if running:
            self.delete_file_btn.setIcon(icons.get_icon("lock", T.TEXT_DISABLED, 15))
            self.delete_file_btn.setToolTip("剪輯中已鎖定刪除")
            self.progress_bar.setValue(0)
            self.progress_status_label.setText("準備開始剪輯...")
        else:
            self.delete_file_btn.setIcon(icons.get_icon("trash", T.TEXT_SECONDARY, 15))
            self.delete_file_btn.setToolTip("永久刪除當前影片")

        self.btn_add_seg.setEnabled((not running) and self._has_video)

    def set_progress(self, percent: int, status_text: str):
        self.progress_bar.setValue(max(0, min(100, percent)))
        self.progress_status_label.setText(status_text)

    def set_warning(self, message: Optional[str]):
        if message:
            self.warn_label.setText(message)
            self.warn_label.setVisible(True)
        else:
            self.warn_label.clear()
            self.warn_label.setVisible(False)

    # --- Progressive Multi-Segment UI ---
    def update_segments(self, segments: List[CutSegment]):
        self.segment_list.clear()
        for idx, seg in enumerate(segments, start=1):
            text = f"#{idx}  {format_time(seg.start, True)} → {format_time(seg.end, True)}  ({seg.duration:.2f}s)"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, idx - 1)
            self.segment_list.addItem(item)

        has_segs = len(segments) > 0
        self.seg_body.setVisible(has_segs)
        self.btn_remove_seg.setVisible(has_segs)
        self.btn_clear_seg.setVisible(has_segs)
        self.merge_segmented.setVisible(len(segments) >= 2)

        if has_segs:
            total = sum(s.duration for s in segments)
            self.seg_count_label.setText(f"{len(segments)} 段 · {total:.1f}s")
        else:
            self.seg_count_label.setText("")

    def _emit_remove_segment(self):
        row = self.segment_list.currentRow()
        if row >= 0:
            self.removeSegmentRequested.emit(row)

    def _on_segment_clicked(self, item: QListWidgetItem):
        idx = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(idx, int):
            self.segmentSelected.emit(idx)
