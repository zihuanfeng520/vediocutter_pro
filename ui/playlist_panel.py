from datetime import datetime
import os
from typing import Dict, List, Optional

from PyQt6.QtCore import QRect, QSize, Qt, QThreadPool, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.thumbnails import ThumbnailSignals, ThumbnailTask
from core.utils import format_duration_badge, format_file_size, scan_video_folder
from ui import icons, theme as T


def _render_thumbnail_pixmap(
    image: Optional[QImage], duration: float, width: int = 120, height: int = 68
) -> QPixmap:
    """Compose a clean rounded 16:9 thumbnail with bottom-right duration pill."""
    pix = QPixmap(width, height)
    pix.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    clip = QPainterPath()
    clip.addRoundedRect(0.0, 0.0, float(width), float(height), 6.0, 6.0)
    painter.setClipPath(clip)

    painter.fillRect(0, 0, width, height, QColor(T.BG_WINDOW))

    if image and not image.isNull():
        scaled = image.scaled(
            width,
            height,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        sx = max(0, (scaled.width() - width) // 2)
        sy = max(0, (scaled.height() - height) // 2)
        painter.drawImage(0, 0, scaled, sx, sy, width, height)
    else:
        ph = icons.render_pixmap("file_video", T.TEXT_MUTED, 20)
        painter.drawPixmap((width - 20) // 2, (height - 20) // 2, ph)

    if duration > 0:
        badge_text = format_duration_badge(duration)
        font = QFont("Consolas", 8, QFont.Weight.DemiBold)
        painter.setFont(font)
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(badge_text) + 8
        th = fm.height() + 2
        bx = width - tw - 4
        by = height - th - 4
        painter.setBrush(QColor(14, 15, 18, 210))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(bx, by, tw, th, 4, 4)
        painter.setPen(QColor(T.TEXT_PRIMARY))
        painter.drawText(QRect(bx, by, tw, th), Qt.AlignmentFlag.AlignCenter, badge_text)

    painter.end()
    return pix


class PlaylistItemWidget(QFrame):
    """Minimal pro playlist item: 120x68 thumbnail, 2-line title, 1-line meta, 3px left accent indicator."""

    def __init__(self, path: str, file_size: int, mtime: float, parent=None):
        super().__init__(parent)
        self.path = path
        self.setObjectName("PlaylistCard")
        self._active = False

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 3px left accent bar (visible only when active)
        self.accent_bar = QFrame()
        self.accent_bar.setFixedWidth(3)
        outer.addWidget(self.accent_bar)

        content = QHBoxLayout()
        content.setContentsMargins(7, 6, 8, 6)
        content.setSpacing(10)

        self.thumb_label = QLabel()
        self.thumb_label.setFixedSize(120, 68)
        self.thumb_label.setPixmap(_render_thumbnail_pixmap(None, 0.0))
        content.addWidget(self.thumb_label)

        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 2, 0, 2)
        info_col.setSpacing(4)

        name = os.path.basename(path)
        self._raw_name = name
        self.title_label = QLabel()
        self.title_label.setWordWrap(True)
        self.title_label.setMaximumHeight(36)
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.title_label.setToolTip(path)
        info_col.addWidget(self.title_label)
        self._update_elided_title()

        dt_str = datetime.fromtimestamp(mtime).strftime("%m/%d") if mtime > 0 else ""
        meta_text = format_file_size(file_size) + (f" · {dt_str}" if dt_str else "")
        self.meta_label = QLabel(meta_text)
        self.meta_label.setObjectName("SecondaryText")
        info_col.addWidget(self.meta_label)
        info_col.addStretch()

        content.addLayout(info_col, 1)
        outer.addLayout(content, 1)
        self._apply_style()

    def set_thumbnail(self, image: Optional[QImage], duration: float):
        self.thumb_label.setPixmap(_render_thumbnail_pixmap(image, duration))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elided_title()

    def _update_elided_title(self):
        avail = max(80, self.width() - 146)
        fm = self.title_label.fontMetrics()
        # Allow up to 2 clean lines; elide smoothly if single long token or >2 lines
        if fm.horizontalAdvance(self._raw_name) <= avail:
            self.title_label.setText(self._raw_name)
        elif " " in self._raw_name:
            self.title_label.setText(fm.elidedText(self._raw_name, Qt.TextElideMode.ElideRight, avail * 2 - 12))
        else:
            self.title_label.setText(fm.elidedText(self._raw_name, Qt.TextElideMode.ElideMiddle, avail))

    def set_active(self, active: bool):
        if self._active != active:
            self._active = active
            self._apply_style()

    def _apply_style(self):
        if self._active:
            self.accent_bar.setStyleSheet(f"background-color: {T.ACCENT}; border-radius: 1px;")
            self.title_label.setStyleSheet(
                f"color: {T.TEXT_PRIMARY}; font-size: 12px; font-weight: 600;"
            )
            self.setStyleSheet(
                f"QFrame#PlaylistCard {{ background-color: {T.BG_CARD}; border: none; border-radius: {T.RADIUS_SM}px; }}"
            )
        else:
            self.accent_bar.setStyleSheet("background-color: transparent;")
            self.title_label.setStyleSheet(
                f"color: {T.TEXT_PRIMARY}; font-size: 12px; font-weight: 500;"
            )
            self.setStyleSheet(
                f"QFrame#PlaylistCard {{ background-color: transparent; border: none; border-radius: {T.RADIUS_SM}px; }}"
                f"QFrame#PlaylistCard:hover {{ background-color: {T.BG_HOVER}; }}"
            )


class PlaylistPanel(QFrame):
    """Left collapsible media playlist sidebar (default 280px, clean neutral surfaces)."""

    openFileRequested = pyqtSignal()
    openFolderRequested = pyqtSignal()
    videoSelected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SidePanel")
        self.setMinimumWidth(260)
        self.setMaximumWidth(420)

        self._current_folder: str = ""
        self._all_entries: List[dict] = []
        self._filtered_paths: List[str] = []
        self._active_path: str = ""
        self._widgets_by_path: Dict[str, PlaylistItemWidget] = {}
        self._thumb_cache: Dict[str, tuple] = {}
        self._generation_id: int = 0

        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(3)
        self._thumb_signals = ThumbnailSignals()
        self._thumb_signals.ready.connect(self._on_thumbnail_ready)

        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 10)
        root.setSpacing(10)

        # Header row
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        title = QLabel("播放清單")
        title.setObjectName("SectionTitle")
        header.addWidget(title)
        header.addStretch()
        self.count_label = QLabel("0 部")
        self.count_label.setObjectName("SecondaryText")
        header.addWidget(self.count_label)
        root.addLayout(header)

        # Action row: 1 secondary button (Open Folder) + 2 icon buttons (Open File, Refresh)
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        self.btn_open_folder = QPushButton(" 開啟資料夾")
        self.btn_open_folder.setObjectName("SecondaryBtn")
        self.btn_open_folder.setIcon(icons.get_icon("folder", T.TEXT_PRIMARY, 15))
        self.btn_open_folder.setFixedHeight(32)
        self.btn_open_folder.clicked.connect(self.openFolderRequested.emit)
        btn_row.addWidget(self.btn_open_folder, 1)

        self.btn_open_file = QPushButton()
        self.btn_open_file.setObjectName("IconBtn")
        self.btn_open_file.setFixedSize(32, 32)
        self.btn_open_file.setIcon(icons.get_icon("file_video", T.TEXT_SECONDARY, 16))
        self.btn_open_file.setToolTip("開啟單一或多部影片")
        self.btn_open_file.clicked.connect(self.openFileRequested.emit)
        btn_row.addWidget(self.btn_open_file)

        self.btn_refresh = QPushButton()
        self.btn_refresh.setObjectName("IconBtn")
        self.btn_refresh.setFixedSize(32, 32)
        self.btn_refresh.setIcon(icons.get_icon("refresh", T.TEXT_SECONDARY, 16))
        self.btn_refresh.setToolTip("重新整理資料夾清單")
        self.btn_refresh.clicked.connect(self.refresh_folder)
        self.btn_refresh.setEnabled(False)
        btn_row.addWidget(self.btn_refresh)
        root.addLayout(btn_row)

        # Search + Sort merged into one clean row
        filter_row = QHBoxLayout()
        filter_row.setSpacing(6)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("搜尋檔名...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.addAction(
            icons.get_icon("search", T.TEXT_MUTED, 14),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        self.search_input.setFixedHeight(30)
        self.search_input.textChanged.connect(self._rebuild_list_view)
        filter_row.addWidget(self.search_input, 1)

        self.sort_combo = QComboBox()
        self.sort_combo.addItems(["最新", "最舊", "名稱", "大小"])
        self.sort_combo.setFixedSize(72, 30)
        self.sort_combo.setToolTip("排序方式")
        self.sort_combo.currentIndexChanged.connect(self._rebuild_list_view)
        filter_row.addWidget(self.sort_combo)
        root.addLayout(filter_row)

        # Current folder subtle caption
        self.folder_label = QLabel("拖放檔案或資料夾至此")
        self.folder_label.setObjectName("SecondaryText")
        root.addWidget(self.folder_label)

        # Empty drop placeholder
        self.drop_placeholder = QPushButton("點擊選擇影片\n或將檔案 / 資料夾拖放至此")
        self.drop_placeholder.setObjectName("DropLabel")
        self.drop_placeholder.setMinimumHeight(160)
        self.drop_placeholder.setCursor(Qt.CursorShape.PointingHandCursor)
        self.drop_placeholder.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.drop_placeholder.clicked.connect(self.openFileRequested.emit)
        root.addWidget(self.drop_placeholder, 1)

        # Playlist list (2px spacing, no divider lines)
        self.list_widget = QListWidget()
        self.list_widget.setSpacing(2)
        self.list_widget.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list_widget.itemClicked.connect(self._on_item_clicked)
        self.list_widget.setVisible(False)
        root.addWidget(self.list_widget, 1)

        # Compact bottom Prev / index / Next bar
        nav_row = QHBoxLayout()
        nav_row.setContentsMargins(0, 2, 0, 0)
        nav_row.setSpacing(8)

        self.btn_prev = QPushButton()
        self.btn_prev.setObjectName("IconBtn")
        self.btn_prev.setFixedSize(32, 30)
        self.btn_prev.setIcon(icons.get_icon("chevron_left", T.TEXT_PRIMARY, 16))
        self.btn_prev.setToolTip("上一部影片　PageUp")
        self.btn_prev.setEnabled(False)
        self.btn_prev.clicked.connect(self.select_previous)
        nav_row.addWidget(self.btn_prev)

        self.nav_index_label = QLabel("- / -")
        self.nav_index_label.setObjectName("SecondaryText")
        self.nav_index_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        nav_row.addWidget(self.nav_index_label, 1)

        self.btn_next = QPushButton()
        self.btn_next.setObjectName("IconBtn")
        self.btn_next.setFixedSize(32, 30)
        self.btn_next.setIcon(icons.get_icon("chevron_right", T.TEXT_PRIMARY, 16))
        self.btn_next.setToolTip("下一部影片　PageDown")
        self.btn_next.setEnabled(False)
        self.btn_next.clicked.connect(self.select_next)
        nav_row.addWidget(self.btn_next)

        root.addLayout(nav_row)

    # --- Public API (preserved) ---
    def current_folder(self) -> str:
        return self._current_folder

    def load_folder(self, folder_path: str, auto_select_first: bool = True) -> List[str]:
        if not folder_path or not os.path.isdir(folder_path):
            return []
        self._current_folder = os.path.normpath(folder_path)
        self.btn_refresh.setEnabled(True)

        short_dir = os.path.basename(self._current_folder) or self._current_folder
        self.folder_label.setText(short_dir)
        self.folder_label.setToolTip(self._current_folder)

        video_files = scan_video_folder(self._current_folder)
        self._set_entries_from_paths(video_files)

        if auto_select_first and self._filtered_paths:
            self.videoSelected.emit(self._filtered_paths[0])
        return self._filtered_paths

    def load_single_files(self, paths: List[str], also_scan_parent_if_single: bool = False):
        valid = [os.path.normpath(p) for p in paths if os.path.isfile(p)]
        if not valid:
            return
        if len(valid) == 1 and also_scan_parent_if_single:
            parent = os.path.dirname(valid[0])
            self.load_folder(parent, auto_select_first=False)
            self.set_active_video(valid[0])
            return

        if len(valid) == 1 and any(
            os.path.normcase(e["path"]) == os.path.normcase(valid[0]) for e in self._all_entries
        ):
            self.set_active_video(valid[0])
            return

        self._current_folder = os.path.dirname(valid[0])
        self.btn_refresh.setEnabled(bool(self._current_folder))
        self.folder_label.setText(f"已選 {len(valid)} 部（按重新整理載入同資料夾）")
        self.folder_label.setToolTip(self._current_folder)
        self._set_entries_from_paths(valid)
        self.set_active_video(valid[0])

    def refresh_folder(self):
        if self._current_folder and os.path.isdir(self._current_folder):
            video_files = scan_video_folder(self._current_folder)
            self._set_entries_from_paths(video_files)

    def _set_entries_from_paths(self, paths: List[str]):
        entries: List[dict] = []
        for p in paths:
            try:
                st = os.stat(p)
                entries.append({
                    "path": os.path.normpath(p),
                    "name": os.path.basename(p),
                    "size": st.st_size,
                    "mtime": st.st_mtime,
                })
            except OSError:
                continue
        self._all_entries = entries
        self._rebuild_list_view()

    def _rebuild_list_view(self):
        self._generation_id += 1
        gen = self._generation_id

        query = self.search_input.text().strip().lower()
        filtered = [e for e in self._all_entries if not query or query in e["name"].lower()]

        sort_idx = self.sort_combo.currentIndex()
        if sort_idx == 0:
            filtered.sort(key=lambda e: e["mtime"], reverse=True)
        elif sort_idx == 1:
            filtered.sort(key=lambda e: e["mtime"])
        elif sort_idx == 2:
            filtered.sort(key=lambda e: e["name"].lower())
        elif sort_idx == 3:
            filtered.sort(key=lambda e: e["size"], reverse=True)

        self._filtered_paths = [e["path"] for e in filtered]
        self._widgets_by_path.clear()
        self.list_widget.clear()

        total = len(self._all_entries)
        shown = len(filtered)
        self.count_label.setText(f"{shown}/{total} 部" if query else f"{total} 部")

        has_items = shown > 0
        self.drop_placeholder.setVisible(not has_items)
        self.list_widget.setVisible(has_items)

        for entry in filtered:
            path = entry["path"]
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setSizeHint(QSize(240, 80))

            card = PlaylistItemWidget(path, entry["size"], entry["mtime"])
            is_act = bool(self._active_path and os.path.normcase(path) == os.path.normcase(self._active_path))
            card.set_active(is_act)

            if path in self._thumb_cache:
                img, dur = self._thumb_cache[path]
                card.set_thumbnail(img, dur)
            else:
                task = ThumbnailTask(
                    path,
                    gen,
                    self._thumb_signals,
                    lambda g: g != self._generation_id,
                )
                self._pool.start(task)

            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, card)
            self._widgets_by_path[path] = card

        self._update_nav_buttons()

    def _on_thumbnail_ready(self, path: str, img: QImage, duration: float):
        self._thumb_cache[path] = (img, duration)
        card = self._widgets_by_path.get(path)
        if card:
            card.set_thumbnail(img, duration)

    def _on_item_clicked(self, item: QListWidgetItem):
        path = item.data(Qt.ItemDataRole.UserRole)
        if path and os.path.isfile(path):
            self.videoSelected.emit(path)

    def set_active_video(self, path: str):
        self._active_path = os.path.normpath(path) if path else ""
        for p, card in self._widgets_by_path.items():
            card.set_active(
                bool(self._active_path and os.path.normcase(p) == os.path.normcase(self._active_path))
            )
        idx = self._current_index()
        if idx >= 0:
            item = self.list_widget.item(idx)
            if item:
                self.list_widget.scrollToItem(item)
        self._update_nav_buttons()

    def remove_video_path(self, path: str) -> Optional[str]:
        norm = os.path.normcase(os.path.normpath(path))
        old_idx = self._current_index()
        self._all_entries = [e for e in self._all_entries if os.path.normcase(e["path"]) != norm]
        self._thumb_cache.pop(os.path.normpath(path), None)
        if self._active_path and os.path.normcase(self._active_path) == norm:
            self._active_path = ""
        self._rebuild_list_view()
        if not self._filtered_paths:
            return None
        next_idx = min(max(0, old_idx), len(self._filtered_paths) - 1)
        return self._filtered_paths[next_idx]

    def _current_index(self) -> int:
        if not self._active_path:
            return -1
        target = os.path.normcase(self._active_path)
        for i, p in enumerate(self._filtered_paths):
            if os.path.normcase(p) == target:
                return i
        return -1

    def _update_nav_buttons(self):
        total = len(self._filtered_paths)
        idx = self._current_index()
        if total == 0 or idx < 0:
            self.btn_prev.setEnabled(False)
            self.btn_next.setEnabled(False)
            self.nav_index_label.setText(f"- / {total}" if total else "- / -")
        else:
            self.btn_prev.setEnabled(idx > 0)
            self.btn_next.setEnabled(idx < total - 1)
            self.nav_index_label.setText(f"{idx + 1} / {total}")

    def select_previous(self):
        idx = self._current_index()
        if idx > 0:
            self.videoSelected.emit(self._filtered_paths[idx - 1])

    def select_next(self):
        idx = self._current_index()
        if 0 <= idx < len(self._filtered_paths) - 1:
            self.videoSelected.emit(self._filtered_paths[idx + 1])

    def stop_background_tasks(self):
        self._generation_id += 1
        self._pool.clear()
        self._pool.waitForDone(1000)
