from typing import List, Optional, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)
from PyQt6.QtWidgets import QSizePolicy, QToolTip, QWidget

from core.utils import format_time
from ui import theme as T


# Human-friendly ruler tick intervals in seconds (prevents duplicate 00:00 00:00 labels)
_NICE_INTERVALS_SEC = (
    0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600,
)


def compute_ruler_ticks(duration_ms: int, track_width_px: float) -> List[Tuple[int, str]]:
    """
    Compute deduplicated, nicely spaced ruler tick positions (ms, formatted_label).
    Guarantees no two ticks share the same formatted label.
    """
    if duration_ms <= 0 or track_width_px <= 20:
        return []
    duration_sec = duration_ms / 1000.0
    max_ticks = max(2, int(track_width_px // 88))
    raw_step = duration_sec / float(max_ticks)

    step_sec = _NICE_INTERVALS_SEC[-1]
    for candidate in _NICE_INTERVALS_SEC:
        if candidate >= raw_step:
            step_sec = candidate
            break

    show_subsec = step_sec < 1.0
    ticks: List[Tuple[int, str]] = []
    seen_labels = set()

    def _fmt(sec: float) -> str:
        if show_subsec:
            s_int = int(sec)
            tenths = int(round((sec - s_int) * 10))
            if tenths == 10:
                s_int += 1
                tenths = 0
            m, s = divmod(s_int, 60)
            return f"{m:02d}:{s:02d}.{tenths}"
        lbl = format_time(sec, show_ms=False)
        return lbl[3:] if lbl.startswith("00:") else lbl

    t = 0.0
    while t <= duration_sec + 1e-6:
        ms = min(duration_ms, int(round(t * 1000)))
        lbl = _fmt(ms / 1000.0)
        if lbl not in seen_labels:
            seen_labels.add(lbl)
            ticks.append((ms, lbl))
        t += step_sec

    # Append final duration tick if sufficiently separated from last tick
    end_lbl = _fmt(duration_sec)
    if end_lbl not in seen_labels and ticks:
        last_ms = ticks[-1][0]
        if (duration_ms - last_ms) / float(duration_ms) * track_width_px >= 52:
            ticks.append((duration_ms, end_lbl))

    return ticks


class DualRangeTimeline(QWidget):
    """
    Refined pro dark dual-handle timeline (56px height):
    - Deduplicated nice-interval time ruler
    - Single accent color (#3DD6C0) for both start & end handles (8px slim bar + rounded cap)
    - 20% opacity accent selection fill with 2px solid accent top/bottom rails
    - Saved multi-cut segments shown cleanly in subtle neutral-accent overlay
    - 1.5px crisp white playhead with rounded accent top triangle
    - Hover shows exact millisecond tooltip
    """

    positionScrubbed = pyqtSignal(int)
    scrubFinished = pyqtSignal(int)
    startChanged = pyqtSignal(int)
    endChanged = pyqtSignal(int)
    wheelNudge = pyqtSignal(int)

    _PAD_X = 12
    _HANDLE_W = 8
    _RULER_H = 16
    _TRACK_Y = 24
    _TRACK_H = 24

    def __init__(self, parent=None):
        super().__init__(parent)
        self._duration_ms: int = 0
        self._position_ms: int = 0
        self._start_ms: int = 0
        self._end_ms: int = 0
        self._saved_segments: List[Tuple[int, int]] = []

        self._drag_mode: Optional[str] = None
        self._hover_target: Optional[str] = None
        self._hover_x: Optional[float] = None

        self.setFixedHeight(56)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    # --- Public API ---
    def duration_ms(self) -> int:
        return self._duration_ms

    def position_ms(self) -> int:
        return self._position_ms

    def start_ms(self) -> int:
        return self._start_ms

    def end_ms(self) -> int:
        return self._end_ms

    def is_dragging_playhead(self) -> bool:
        return self._drag_mode == "playhead"

    def reset(self):
        self._duration_ms = 0
        self._position_ms = 0
        self._start_ms = 0
        self._end_ms = 0
        self._saved_segments = []
        self._drag_mode = None
        self.update()

    def set_duration_ms(self, duration_ms: int, reset_range: bool = True):
        self._duration_ms = max(0, int(duration_ms))
        if reset_range:
            self._start_ms = 0
            self._end_ms = self._duration_ms
            self._position_ms = 0
        else:
            self._start_ms = max(0, min(self._start_ms, self._duration_ms))
            self._end_ms = max(self._start_ms, min(self._end_ms, self._duration_ms))
            self._position_ms = max(0, min(self._position_ms, self._duration_ms))
        self.update()

    def set_position_ms(self, pos_ms: int):
        if self._drag_mode == "playhead":
            return
        self._position_ms = max(0, min(int(pos_ms), max(0, self._duration_ms)))
        self.update()

    def set_start_ms(self, start_ms: int, emit_signal: bool = True):
        clamped = max(0, min(int(start_ms), self._end_ms))
        if clamped != self._start_ms:
            self._start_ms = clamped
            self.update()
            if emit_signal:
                self.startChanged.emit(self._start_ms)

    def set_end_ms(self, end_ms: int, emit_signal: bool = True):
        clamped = max(self._start_ms, min(int(end_ms), self._duration_ms))
        if clamped != self._end_ms:
            self._end_ms = clamped
            self.update()
            if emit_signal:
                self.endChanged.emit(self._end_ms)

    def set_range_ms(self, start_ms: int, end_ms: int, emit_signal: bool = True):
        s = max(0, min(int(start_ms), self._duration_ms))
        e = max(s, min(int(end_ms), self._duration_ms))
        changed_s = s != self._start_ms
        changed_e = e != self._end_ms
        self._start_ms = s
        self._end_ms = e
        self.update()
        if emit_signal:
            if changed_s:
                self.startChanged.emit(self._start_ms)
            if changed_e:
                self.endChanged.emit(self._end_ms)

    def set_saved_segments(self, segments_ms: List[Tuple[int, int]]):
        self._saved_segments = list(segments_ms)
        self.update()

    # --- Coordinate helpers ---
    def _track_rect(self) -> QRectF:
        w = max(10.0, float(self.width() - self._PAD_X * 2))
        return QRectF(float(self._PAD_X), float(self._TRACK_Y), w, float(self._TRACK_H))

    def _ms_to_x(self, ms: int) -> float:
        r = self._track_rect()
        if self._duration_ms <= 0:
            return r.left()
        frac = max(0.0, min(1.0, ms / float(self._duration_ms)))
        return r.left() + frac * r.width()

    def _x_to_ms(self, x: float) -> int:
        r = self._track_rect()
        if self._duration_ms <= 0 or r.width() <= 0:
            return 0
        frac = max(0.0, min(1.0, (x - r.left()) / r.width()))
        return int(round(frac * self._duration_ms))

    def _handle_rect(self, ms: int) -> QRectF:
        x = self._ms_to_x(ms)
        return QRectF(x - self._HANDLE_W / 2.0, self._TRACK_Y - 1, self._HANDLE_W, self._TRACK_H + 2)

    def _hit_test(self, pos: QPointF) -> str:
        if self._duration_ms <= 0:
            return "playhead"
        if pos.y() < self._TRACK_Y - 2:
            return "playhead"
        sx = self._ms_to_x(self._start_ms)
        ex = self._ms_to_x(self._end_ms)
        px = self._ms_to_x(self._position_ms)

        dist_s = abs(pos.x() - sx)
        dist_e = abs(pos.x() - ex)
        dist_p = abs(pos.x() - px)

        if dist_s <= 9 and dist_e <= 9:
            return "start" if pos.x() <= (sx + ex) / 2.0 else "end"
        if dist_s <= 9 and dist_s <= dist_p:
            return "start"
        if dist_e <= 9 and dist_e <= dist_p:
            return "end"
        return "playhead"

    # --- Mouse & wheel ---
    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or not self.isEnabled() or self._duration_ms <= 0:
            return super().mousePressEvent(event)
        pos = event.position()
        self._drag_mode = self._hit_test(pos)
        self._apply_drag(pos.x())
        event.accept()

    def mouseMoveEvent(self, event):
        pos = event.position()
        self._hover_x = pos.x()

        if self._duration_ms > 0 and self.isEnabled():
            hover_ms = self._x_to_ms(pos.x())
            QToolTip.showText(
                event.globalPosition().toPoint(),
                format_time(hover_ms / 1000.0, show_ms=True),
                self,
            )

        if self._drag_mode:
            self._apply_drag(pos.x())
            event.accept()
            return

        hit = self._hit_test(pos) if (self._duration_ms > 0 and self.isEnabled()) else None
        if hit != self._hover_target:
            self._hover_target = hit
            self.setCursor(
                Qt.CursorShape.SizeHorCursor
                if hit in ("start", "end")
                else Qt.CursorShape.PointingHandCursor
            )
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._drag_mode:
            mode = self._drag_mode
            self._drag_mode = None
            target_ms = (
                self._position_ms
                if mode == "playhead"
                else (self._start_ms if mode == "start" else self._end_ms)
            )
            self.scrubFinished.emit(target_ms)
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        self._hover_x = None
        self._hover_target = None
        self.update()
        super().leaveEvent(event)

    def wheelEvent(self, event):
        if not self.isEnabled() or self._duration_ms <= 0:
            return
        delta = event.angleDelta().y()
        if delta != 0:
            self.wheelNudge.emit(1 if delta > 0 else -1)
            event.accept()

    def _apply_drag(self, x: float):
        ms = self._x_to_ms(x)
        if self._drag_mode == "start":
            ms = min(ms, self._end_ms)
            if ms != self._start_ms:
                self._start_ms = ms
                self._position_ms = ms
                self.startChanged.emit(ms)
                self.positionScrubbed.emit(ms)
                self.update()
        elif self._drag_mode == "end":
            ms = max(ms, self._start_ms)
            if ms != self._end_ms:
                self._end_ms = ms
                self._position_ms = ms
                self.endChanged.emit(ms)
                self.positionScrubbed.emit(ms)
                self.update()
        elif self._drag_mode == "playhead":
            self._position_ms = ms
            self.positionScrubbed.emit(ms)
            self.update()

    # --- Painting ---
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        r = self._track_rect()
        self._draw_ruler(painter, r)

        # Base track
        track_path = QPainterPath()
        track_path.addRoundedRect(r, 6.0, 6.0)
        painter.fillPath(track_path, QColor(T.BG_CARD))
        painter.setPen(QPen(QColor(T.BORDER), 1.0))
        painter.drawPath(track_path)

        if self._duration_ms <= 0:
            painter.setPen(QColor(T.TEXT_MUTED))
            painter.setFont(QFont("Microsoft JhengHei UI", 9))
            painter.drawText(r, Qt.AlignmentFlag.AlignCenter, "載入影片以啟用時間軸")
            return

        accent = QColor(T.ACCENT)
        accent_hover = QColor(T.ACCENT_HOVER)

        # Saved multi-cut segments (subtle neutral-accent pill)
        for seg_s, seg_e in self._saved_segments:
            x1 = self._ms_to_x(seg_s)
            x2 = self._ms_to_x(seg_e)
            if x2 > x1:
                seg_r = QRectF(x1, r.top() + 3, max(2.0, x2 - x1), r.height() - 6)
                painter.fillRect(seg_r, QColor(232, 234, 237, 26))
                painter.setPen(QPen(QColor(232, 234, 237, 90), 1.0))
                painter.drawRect(seg_r)

        # Active selection [start, end]: 20% opacity accent fill + 2px top/bottom accent rails
        sx = self._ms_to_x(self._start_ms)
        ex = self._ms_to_x(self._end_ms)
        if ex > sx:
            sel_rect = QRectF(sx, r.top(), ex - sx, r.height())
            fill = QColor(accent)
            fill.setAlpha(51)  # 20% opacity
            painter.fillRect(sel_rect, fill)

            rail_pen = QPen(accent, 2.0)
            painter.setPen(rail_pen)
            painter.drawLine(QPointF(sx, r.top() + 1.0), QPointF(ex, r.top() + 1.0))
            painter.drawLine(QPointF(sx, r.bottom() - 1.0), QPointF(ex, r.bottom() - 1.0))

        # Subtle hover hairline
        if self._hover_x is not None and r.left() <= self._hover_x <= r.right():
            painter.setPen(QPen(QColor(232, 234, 237, 45), 1.0))
            painter.drawLine(QPointF(self._hover_x, r.top()), QPointF(self._hover_x, r.bottom()))

        # Unified-accent slim Start & End handles (8px wide, rounded caps)
        self._draw_handle(
            painter,
            self._handle_rect(self._start_ms),
            accent_hover if self._hover_target == "start" or self._drag_mode == "start" else accent,
        )
        self._draw_handle(
            painter,
            self._handle_rect(self._end_ms),
            accent_hover if self._hover_target == "end" or self._drag_mode == "end" else accent,
        )

        # Playhead: 1.5px white line + small rounded accent top triangle
        px = self._ms_to_x(self._position_ms)
        painter.setPen(QPen(QColor(T.TEXT_PRIMARY), 1.5))
        painter.drawLine(QPointF(px, self._TRACK_Y - 3), QPointF(px, r.bottom() + 3))

        tri = QPolygonF([
            QPointF(px - 5.0, self._TRACK_Y - 9.5),
            QPointF(px + 5.0, self._TRACK_Y - 9.5),
            QPointF(px, self._TRACK_Y - 2.5),
        ])
        painter.setBrush(accent)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPolygon(tri)

    def _draw_ruler(self, painter: QPainter, r: QRectF):
        if self._duration_ms <= 0:
            return
        ticks = compute_ruler_ticks(self._duration_ms, r.width())
        font = QFont("Consolas", 8)
        painter.setFont(font)

        for idx, (ms, label) in enumerate(ticks):
            x = self._ms_to_x(ms)
            painter.setPen(QPen(QColor(T.BORDER), 1.0))
            painter.drawLine(QPointF(x, self._RULER_H + 1), QPointF(x, self._RULER_H + 5))

            painter.setPen(QColor(T.TEXT_MUTED))
            if idx == 0:
                align = Qt.AlignmentFlag.AlignLeft
                tx = x
            elif ms >= self._duration_ms - 10:
                align = Qt.AlignmentFlag.AlignRight
                tx = x - 52
            else:
                align = Qt.AlignmentFlag.AlignCenter
                tx = x - 26
            painter.drawText(QRectF(tx, 1, 52, 13), align, label)

    @staticmethod
    def _draw_handle(painter: QPainter, rect: QRectF, color: QColor):
        path = QPainterPath()
        path.addRoundedRect(rect, 4.0, 4.0)
        painter.fillPath(path, color)

        # Subtle dark inner grip dot/line
        cx = rect.center().x()
        painter.setPen(QPen(QColor(T.ACCENT_TEXT), 1.3))
        painter.drawLine(QPointF(cx, rect.top() + 7.0), QPointF(cx, rect.bottom() - 7.0))
