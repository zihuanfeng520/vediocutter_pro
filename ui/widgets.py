"""Custom polished UI controls: ToggleSwitch, SegmentedControl, CollapsibleSection, TimecodeCapsule."""

from typing import List, Tuple

from PyQt6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    pyqtProperty,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui import icons, theme


class ToggleSwitch(QCheckBox):
    """Animated pill toggle switch, drop-in replacement for QCheckBox."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._offset = 0.0
        self._anim = QPropertyAnimation(self, b"thumb_offset", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(24)

    @pyqtProperty(float)
    def thumb_offset(self) -> float:
        return self._offset

    @thumb_offset.setter
    def thumb_offset(self, val: float):
        self._offset = val
        self.update()

    def _animate(self, checked: bool):
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def setChecked(self, checked: bool):
        super().setChecked(checked)
        self._offset = 1.0 if checked else 0.0
        self.update()

    def sizeHint(self) -> QSize:
        fm = self.fontMetrics()
        tw = fm.horizontalAdvance(self.text()) if self.text() else 0
        return QSize(38 + (8 + tw if tw else 0), 24)

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        track_w, track_h = 34.0, 18.0
        y = (self.height() - track_h) / 2.0
        track_rect = QRectF(0.0, y, track_w, track_h)

        # Interpolate track color
        if not self.isEnabled():
            bg = QColor(theme.BG_CARD)
            thumb_c = QColor(theme.TEXT_DISABLED)
        else:
            c0 = QColor("#2B303A")
            c1 = QColor(theme.ACCENT)
            t = self._offset
            bg = QColor(
                int(c0.red() + (c1.red() - c0.red()) * t),
                int(c0.green() + (c1.green() - c0.green()) * t),
                int(c0.blue() + (c1.blue() - c0.blue()) * t),
            )
            thumb_c = QColor("#0B1412" if t > 0.5 else "#D6DAE2")

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(track_rect, track_h / 2.0, track_h / 2.0)

        # Thumb circle
        r = 6.5
        cx = 9.0 + self._offset * (track_w - 18.0)
        cy = y + track_h / 2.0
        painter.setBrush(thumb_c)
        painter.drawEllipse(QPointF(cx, cy), r, r)

        # Label text
        if self.text():
            painter.setPen(QColor(theme.TEXT_PRIMARY if self.isEnabled() else theme.TEXT_DISABLED))
            text_rect = QRectF(track_w + 10.0, 0.0, self.width() - track_w - 10.0, float(self.height()))
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())


class SegmentedControl(QFrame):
    """Sleek pill segmented control backed by checkable QPushButtons inside a QButtonGroup."""

    def __init__(self, labels: List[str], parent=None):
        super().__init__(parent)
        self.setObjectName("SegmentedControl")
        self.buttons: List[QPushButton] = []
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)

        for idx, lbl in enumerate(labels):
            btn = QPushButton(lbl)
            btn.setObjectName("SegmentBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setFixedHeight(28)
            if idx == 0:
                btn.setChecked(True)
            self._group.addButton(btn, idx)
            self.buttons.append(btn)
            lay.addWidget(btn, 1)


class CollapsibleSection(QWidget):
    """Smoothly animates maximumHeight between 0 and content height (160ms)."""

    def __init__(self, content: QWidget, expanded: bool = False, parent=None):
        super().__init__(parent)
        self._content = content
        self._expanded = expanded

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(content)

        self._anim = QPropertyAnimation(self, b"maximumHeight", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.finished.connect(self._on_anim_finished)

        if not expanded:
            self.setMaximumHeight(0)
            self.setVisible(False)
        else:
            self.setMaximumHeight(16777215)
            self.setVisible(True)

    def set_expanded(self, expanded: bool, animate: bool = True):
        if expanded == self._expanded and self.isVisible() == expanded:
            return
        self._expanded = expanded
        self._anim.stop()

        target_h = self._content.sizeHint().height() + 4
        if not animate:
            self.setVisible(expanded)
            self.setMaximumHeight(16777215 if expanded else 0)
            return

        if expanded:
            self.setVisible(True)
            self._anim.setStartValue(self.maximumHeight() if self.maximumHeight() < 10000 else 0)
            self._anim.setEndValue(max(target_h, 20))
            self._anim.start()
        else:
            start_h = self.height() if self.height() > 0 else target_h
            self.setMaximumHeight(start_h)
            self._anim.setStartValue(start_h)
            self._anim.setEndValue(0)
            self._anim.start()

    def _on_anim_finished(self):
        if self._expanded:
            self.setMaximumHeight(16777215)
        else:
            self.setVisible(False)


class TimecodeCapsule(QFrame):
    """
    Clean compact pill displaying `IN 00:00:02.153` or `OUT 00:00:07.004`.
    Clicking the timecode switches it into an inline monospace QLineEdit.
    Companion mini icon buttons handle set-from-current and jump-to.
    """

    timecodeSubmitted = pyqtSignal(str)
    setFromCurrentClicked = pyqtSignal()
    jumpClicked = pyqtSignal()
    stepClicked = pyqtSignal(str)  # 'back' | 'fwd'

    def __init__(self, tag: str, mark_icon_name: str, shortcut_hint: str, parent=None):
        super().__init__(parent)
        self.setObjectName("TimecodeCapsule")
        self._tag = tag

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 3, 4, 3)
        lay.setSpacing(4)

        self.tag_lbl = QLabel(tag)
        self.tag_lbl.setObjectName("CapsuleTag")
        lay.addWidget(self.tag_lbl)

        self.display_btn = QPushButton("00:00:00.000")
        self.display_btn.setObjectName("CapsuleTimeBtn")
        self.display_btn.setCursor(Qt.CursorShape.IBeamCursor)
        self.display_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.display_btn.setToolTip("點擊直接輸入時間碼")
        self.display_btn.clicked.connect(self._start_edit)
        lay.addWidget(self.display_btn)

        self.edit = QLineEdit("00:00:00.000")
        self.edit.setObjectName("CapsuleTimeEdit")
        self.edit.setFixedWidth(96)
        self.edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.edit.setVisible(False)
        self.edit.editingFinished.connect(self._finish_edit)
        lay.addWidget(self.edit)

        self.btn_back = QPushButton()
        self.btn_back.setObjectName("MiniIconBtn")
        self.btn_back.setFixedSize(22, 22)
        self.btn_back.setIcon(icons.get_icon("chevron_left", theme.TEXT_SECONDARY, 14))
        self.btn_back.setToolTip(f"{tag} 微調後退")
        self.btn_back.clicked.connect(lambda: self.stepClicked.emit("back"))
        lay.addWidget(self.btn_back)

        self.btn_fwd = QPushButton()
        self.btn_fwd.setObjectName("MiniIconBtn")
        self.btn_fwd.setFixedSize(22, 22)
        self.btn_fwd.setIcon(icons.get_icon("chevron_right", theme.TEXT_SECONDARY, 14))
        self.btn_fwd.setToolTip(f"{tag} 微調前進")
        self.btn_fwd.clicked.connect(lambda: self.stepClicked.emit("fwd"))
        lay.addWidget(self.btn_fwd)

        self.btn_mark = QPushButton()
        self.btn_mark.setObjectName("MiniIconBtn")
        self.btn_mark.setFixedSize(24, 22)
        self.btn_mark.setIcon(icons.get_icon(mark_icon_name, theme.ACCENT, 14))
        self.btn_mark.setToolTip(f"設為當前位置　{shortcut_hint}")
        self.btn_mark.clicked.connect(self.setFromCurrentClicked.emit)
        lay.addWidget(self.btn_mark)

        self.btn_jump = QPushButton()
        self.btn_jump.setObjectName("MiniIconBtn")
        self.btn_jump.setFixedSize(24, 22)
        self.btn_jump.setIcon(icons.get_icon("jump_to", theme.TEXT_SECONDARY, 14))
        self.btn_jump.setToolTip(f"跳至 {tag} 時間點")
        self.btn_jump.clicked.connect(self.jumpClicked.emit)
        lay.addWidget(self.btn_jump)

    def set_time_text(self, text: str):
        self.display_btn.setText(text)
        if not self.edit.hasFocus():
            self.edit.setText(text)

    def _start_edit(self):
        if not self.isEnabled():
            return
        self.edit.setText(self.display_btn.text())
        self.display_btn.setVisible(False)
        self.edit.setVisible(True)
        self.edit.setFocus()
        self.edit.selectAll()

    def _finish_edit(self):
        if not self.edit.isVisible():
            return
        text = self.edit.text()
        self.edit.setVisible(False)
        self.display_btn.setVisible(True)
        self.timecodeSubmitted.emit(text)
