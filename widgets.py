# SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QRect, QThread, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QWidget, QDialog, QLineEdit, QPushButton, QLabel, QComboBox,
    QDialogButtonBox, QSpinBox, QDoubleSpinBox, QVBoxLayout, QHBoxLayout, QFormLayout,
    QSizePolicy, QSlider, QProgressBar)

import media

STYLE = """
QWidget {font: 13px 'Segoe UI'; color: #e4e8f4; background: #151922;}
QWidget#rail, QWidget#rail QWidget, QWidget#toolbar, QWidget#toolbar QLabel {background: #1b202c;}
QWidget#paper {background:#0f131b;}
QLabel {background:transparent;}
QLabel#brand {font-size:18px; font-weight:650; color:#f6f7ff;}
QLabel#muted {color:#a2afc5; font-size:12px;}
QLabel#eyebrow {color:#9daec7; font-size:11px; font-weight:650; letter-spacing:1px; margin-top:6px;}
QLabel#heading {font-size:16px; font-weight:600;}
QLabel#success {color:#68ddbd;}
QPushButton, QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QWidget#rail QPushButton {
    background:#272e3e; color:#edf0fa; border:1px solid #363f54; border-radius:6px;
    padding:6px 10px; min-height:18px;}
QPushButton {font-weight:550;}
QPushButton:hover, QWidget#rail QPushButton:hover, QComboBox:hover {background:#36405a; border-color:#576481;}
QPushButton:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {border:1px solid #83a4ff;}
QPushButton:checked, QWidget#rail QPushButton:checked {background:#283b5d; color:#b5d3ff; border:1px solid #3d5d8a;}
QPushButton#primary {background:#95baff;border-color:#95baff;color:#0b1b33;font-weight:650;}
QPushButton#primary:hover {background:#b7d2ff;}
QPushButton:disabled, QPushButton#primary:disabled {color:#75849f;background:#222837;border-color:#293243;}
QPushButton#nav, QWidget#rail QPushButton#nav {text-align:left;background:transparent;border:1px solid transparent;color:#b9c6dc;padding:8px 11px;}
QWidget#rail QPushButton#nav:checked {background:#2a3956;color:#d6e7ff;border:1px solid #405274;}
QWidget#rail QPushButton#nav:hover {background:#2a3244;}
QComboBox QAbstractItemView, QListWidget {border:1px solid #313b4d;outline:none;background:#191f2b;selection-background-color:#354e77;}
QListWidget::item {padding:6px;border-radius:4px;}
QListWidget::item:selected {color:white; background:#314972;}
QLineEdit, QSpinBox, QDoubleSpinBox {background:#10151f; padding:5px 8px;}
QCheckBox {spacing:8px;padding:4px 0;}
QCheckBox::indicator {min-width:16px;min-height:16px;}
QTabWidget::pane {border:none;border-top:1px solid #363e50;}
QTabBar::tab {padding:10px 7px;color:#aebdd5;border-bottom:2px solid transparent;}
QTabBar::tab:selected {color:#bbd8ff;border-color:#87b7ff;}
QTabBar::tab:hover {background:#252c3c;}
QScrollArea {border:0;}
QScrollBar:vertical {background:#171c25;width:10px;}
QScrollBar::handle:vertical {background:#414c62;min-height:28px;border-radius:4px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QProgressBar {background:#2a3345; border:0; border-radius:3px; max-height:6px;}
QProgressBar::chunk {background:#76dbbd; border-radius:3px;}
QToolTip {background:#2b354a;color:white;border:1px solid #536382;padding:5px;}
QDialog {background:#151922;}
"""


def label(text, kind="", wrap=False):
    item = QLabel(text)
    item.setTextFormat(Qt.PlainText)
    item.setObjectName(kind)
    item.setWordWrap(wrap)
    return item


def btn(text, fn=None, kind="", tip=""):
    b = QPushButton(text)
    b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    b.setAutoDefault(False)
    if fn:
        b.clicked.connect(lambda: fn())
    if tip:
        b.setToolTip(tip)
    return b


def row(*items):
    line = QHBoxLayout()
    line.setSpacing(7)
    for item in items:
        if item is None:
            line.addStretch(1)
        else:
            line.addWidget(item)
    return line


def combo(values):
    item = QComboBox()
    item.addItems(values)
    return item


def spin(low, high, value, suffix="", decimals=False):
    box = QDoubleSpinBox() if decimals else QSpinBox()
    box.setRange(low, high)
    if decimals:
        box.setSingleStep(.1)
    box.setSuffix(suffix)
    box.setValue(value)
    box.setKeyboardTracking(False)
    return box


def pix(image):
    im = image.convert("RGBA")
    return QPixmap.fromImage(QImage(im.tobytes(), im.width, im.height,
                                   im.width*4, QImage.Format_RGBA8888).copy())


class Canvas(QWidget):
    selected = Signal(str)
    hover = Signal(str)

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.img = None
        self.hits = []
        self.over = None

    def show_image(self, image, hits):
        self.img = pix(image)
        self.hits = hits.copy()
        self.update()

    def paintEvent(self, event):
        if not self.img:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#10141d"))
        for y in range(10, self.height(), 20):
            for x in range(10, self.width(), 20):
                p.fillRect(x, y, 1, 1, QColor("#394152"))
        dims = self.img.size().scaled(self.width()-28, self.height()-28, Qt.KeepAspectRatio)
        self.area = QRect(0, 0, dims.width(), dims.height())
        self.area.moveCenter(self.rect().center())
        p.drawPixmap(self.area, self.img)
        if self.over and self.over in self.hits:
            (l, t, r, b), _ = self.over
            p.translate(self.area.topLeft())
            p.scale(self.area.width()/self.img.width(), self.area.height()/self.img.height())
            p.setPen(QPen(QColor("#131f39"), 4))
            p.drawRect(l, t, r-l, b-t)
            p.setPen(QPen(QColor("#80efff"), 2))
            p.drawRect(l, t, r-l, b-t)
        p.end()

    def target(self, pos):
        if not hasattr(self, "area") or not self.area.contains(pos):
            return None
        x = (pos.x()-self.area.x())*self.img.width()/self.area.width()
        y = (pos.y()-self.area.y())*self.img.height()/self.area.height()
        for box, key in reversed(self.hits):
            if box[0] <= x < box[2] and box[1] <= y < box[3]:
                return box, key

    def mouseMoveEvent(self, event):
        item = self.target(event.position().toPoint())
        if item != self.over:
            self.over = item
            self.setCursor(Qt.PointingHandCursor if item else Qt.ArrowCursor)
            self.hover.emit(item[1] if item else "")
            self.update()

    def mousePressEvent(self, event):
        item = self.target(event.position().toPoint())
        if item:
            self.selected.emit(item[1])

    def leaveEvent(self, event):
        self.over = None
        self.hover.emit("")
        self.update()


class Dialog(QDialog):
    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(390)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(22, 20, 22, 20)
        self.box.setSpacing(14)
        self.box.addWidget(label(title, "brand"))
        self.form = QFormLayout()
        self.form.setSpacing(10)
        self.box.addLayout(self.form)

    def actions(self, ok):
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Ok)
        buttons.button(QDialogButtonBox.Ok).setText(ok)
        buttons.button(QDialogButtonBox.Ok).setObjectName("primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.box.addWidget(buttons)


class Crop(Dialog):
    def __init__(self, parent, image, key, dims):
        super().__init__(parent, f"{key}.png   ·   {dims[0]} × {dims[1]}")
        self.source = image
        self.dims = dims
        self.preview = label("")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(480, 240)
        self.preview.setStyleSheet("background:#353e50;border-radius:8px;")
        self.form.addRow(self.preview)
        self.mode = combo(["Crop", "Fit", "Stretch"])
        self.form.addRow("Resize", self.mode)
        self.sliders = []
        for text, low, high, value in (("Horizontal", 0, 100, 50), ("Vertical", 0, 100, 50),
                                        ("Zoom", 100, 400, 100), ("Opacity", 0, 100, 100)):
            item = QSlider(Qt.Horizontal)
            item.setRange(low, high)
            item.setValue(value)
            self.sliders.append(item)
            self.form.addRow(text, item)
            item.valueChanged.connect(self.refresh)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.form.addRow(row(btn("Rotate 90°", lambda: self.transform(90)),
                             btn("Flip horizontal", lambda: self.transform(0))))
        self.actions("Apply image")
        self.refresh()

    def transform(self, turn):
        self.source = self.source.rotate(90, expand=True) if turn else media.ImageOps.mirror(self.source)
        self.refresh()

    def refresh(self):
        mode = self.mode.currentText()
        for s in self.sliders[:2]:
            s.setEnabled(mode != "Stretch")
        self.sliders[2].setEnabled(mode == "Crop")
        self.result = media.fit(self.source, self.dims, mode, *(s.value() for s in self.sliders))
        self.preview.setPixmap(pix(self.result).scaled(470, 230, Qt.KeepAspectRatio, Qt.SmoothTransformation))


class Worker(QThread):
    tick = Signal(int, str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.error = None
        self.result = None

    def run(self):
        try:
            self.result = self.fn(self.tick.emit)
        except Exception as exc:
            self.error = str(exc) or type(exc).__name__
        finally:
            self.fn = None


def background(parent, title, fn):
    job = Worker(fn)
    class Wait(QDialog):
        def reject(self):
            if not job.isRunning():
                super().reject()
    wait = Wait(parent)
    wait.setWindowTitle(title)
    wait.setWindowFlag(Qt.WindowCloseButtonHint, False)
    layout = QVBoxLayout(wait)
    line = label(title)
    bar = QProgressBar()
    bar.setRange(0, 0)
    bar.setTextVisible(False)
    layout.addWidget(line)
    layout.addWidget(bar)
    wait.setMinimumWidth(400)

    def on_tick(n, text):
        line.setText(f"{n}%   {text}")
        bar.setRange(0, 100)
        bar.setValue(n)
    job.tick.connect(on_tick)
    job.finished.connect(wait.accept)
    QTimer.singleShot(0, job.start)
    wait.exec()
    job.wait()
    if job.error:
        raise ValueError(job.error)
    return job.result
