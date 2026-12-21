from __future__ import annotations

import sys
import time
import uuid
import threading
import traceback
from functools import partial
from typing import Callable
from dataclasses import dataclass

from qtpy import QtWidgets, QtCore, QtGui

from ayon_core import style

from .utils import (
    install_ffmpeg,
    install_oiio,
    InstallTracker,
)


@dataclass
class ErrorInfo:
    message: str
    detail: str | None


class InstallItem:
    def __init__(self, tracker: InstallTracker, func: Callable):
        self._id = uuid.uuid4().hex
        self._func = partial(func, tracker)
        self._tracker = tracker
        self._thread = None
        self._error: ErrorInfo | None = None

    @property
    def id(self) -> str:
        return self._id

    @property
    def title(self) -> str:
        return self._tracker.get_title()

    @property
    def failed(self) -> bool:
        return self._error is not None

    @property
    def success(self) -> bool:
        return self._tracker.get_finished() and self._tracker.get_success()

    @property
    def install_finished(self) -> bool:
        return self._tracker.get_finished()

    @property
    def error(self) -> ErrorInfo | None:
        return self._error

    @property
    def progress(self) -> int:
        return self._tracker.get_progress()

    @property
    def label(self) -> str:
        return self._tracker.get_label()

    @property
    def finished(self) -> bool:
        if self._thread is None:
            return True
        return not self._thread.is_alive()

    def _start(self):
        try:
            self._func()

        except PermissionError:
            traceback.print_exc()
            self._error = ErrorInfo(
                "Failed: Missing permissions",
                "Failed to download or extract files because"
                " of missing permissions on disk."
                "\n\nPlease contact your administrator.",
            )

        except Exception:
            tb = "".join(traceback.format_exception(*sys.exc_info()))
            # Print exception to console
            print(tb)
            self._error = ErrorInfo(
                "Failed: Unknown error",
                "An unknown error occurred while downloading or extracting."
                "\n\nPlease contact your administrator.\n\n"
                f"{tb}"
            )

    def install(self):
        if self._tracker.get_finished():
            return

        if self._thread is None:
            self._thread = threading.Thread(target=self._start)
            self._thread.start()

    def finish(self):
        if self._thread is None:
            return
        self._thread.join()
        self._thread = None


class DownloadController:
    def __init__(self, ffmpeg: bool, oiio: bool):
        # Show only tools that are installed
        items = []
        if ffmpeg:
            items.append(
                InstallItem(InstallTracker("FFmpeg"), install_ffmpeg)
            )
        if oiio:
            items.append(
                InstallItem(InstallTracker("OpenImageIO"), install_oiio)
            )

        self._items = items
        self._items_by_id = {
            item.id: item
            for item in items
        }
        self._install_started = False
        self._install_finished = False

    def items(self):
        for item_id, item in self._items_by_id.items():
            yield item_id, item

    @property
    def install_items(self):
        for item in self._items:
            yield item

    @property
    def install_started(self) -> bool:
        return self._install_started

    @property
    def install_finished(self) -> bool:
        return self._install_finished

    @property
    def install_failed(self):
        for item in self.install_items:
            # Install can fail without exception, e.g. when no source
            #   provided valid tool
            if item.failed or not item.success:
                return True
        return False

    @property
    def is_installing(self) -> bool:
        if not self._install_started or self._install_finished:
            return False

        for item in self.install_items:
            if not item.finished:
                return True
        return False

    def start_install(self):
        if self._install_started:
            return
        self._install_started = True
        for item in self.install_items:
            item.install()

    def finish_install(self):
        if self._install_finished:
            return
        for item in self.install_items:
            item.finish()
        self._install_finished = True


# Colors and sizes of 'AYProgressBar' from 'ayon_core.ui' (ayon-core 1.9.8+).
#   It can't be imported because the addon supports older ayon-core.
TRACK_COLOR = "#424a57"
PROGRESS_COLOR = "#8fceff"
SUCCESS_COLOR = "#23e0a9"
FAILED_COLOR = "#ffb4ab"
DIM_TEXT_COLOR = "#9aa0a7"
BAR_HEIGHT = 6
VALUE_SPACING = 6
# Milliseconds for the indeterminate chunk to cross the whole bar
SWEEP_DURATION_MS = 1200
SWEEP_RATIO = 0.3


class InstallProgressBar(QtWidgets.QWidget):
    """Thin progress bar drawn like 'AYProgressBar' in ayon-core.

    Percentage is drawn right of the track. Negative value shows
    indeterminate sweep, which moves with each repaint.

    """
    def __init__(self, parent: QtWidgets.QWidget):
        super().__init__(parent)
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding,
            QtWidgets.QSizePolicy.Fixed,
        )
        self._value = 0
        self._color = PROGRESS_COLOR
        self._show_value = False

    def set_progress(
        self, value: int, color: str, show_value: bool = False
    ):
        self._value = value
        self._color = color
        self._show_value = show_value
        self.update()

    def _value_width(self) -> int:
        return max(40, self.fontMetrics().horizontalAdvance("100%"))

    def sizeHint(self) -> QtCore.QSize:
        return QtCore.QSize(
            200 + self._value_width() + VALUE_SPACING,
            max(BAR_HEIGHT, self.fontMetrics().height()),
        )

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setPen(QtCore.Qt.NoPen)

        # Space for percentage is reserved also when it is not shown,
        #   so the track does not change width
        value_width = self._value_width()
        width = self.width() - value_width - VALUE_SPACING
        radius = BAR_HEIGHT / 2.0
        top = (self.height() - BAR_HEIGHT) / 2.0
        track = QtCore.QRectF(0, top, width, BAR_HEIGHT)
        painter.setBrush(QtGui.QColor(TRACK_COLOR))
        painter.drawRoundedRect(track, radius, radius)

        painter.setBrush(QtGui.QColor(self._color))
        if self._value < 0:
            sweep = (
                time.monotonic() * 1000 % SWEEP_DURATION_MS
            ) / SWEEP_DURATION_MS
            chunk_width = width * SWEEP_RATIO
            pos_x = -chunk_width + sweep * (width + chunk_width)
            painter.setClipRect(track)
            painter.drawRoundedRect(
                QtCore.QRectF(pos_x, top, chunk_width, BAR_HEIGHT),
                radius,
                radius,
            )
            painter.setClipping(False)

        elif self._value > 0:
            chunk_width = width * min(self._value, 100) / 100
            painter.drawRoundedRect(
                QtCore.QRectF(0, top, chunk_width, BAR_HEIGHT),
                radius,
                radius,
            )

        if self._show_value:
            painter.setPen(QtGui.QColor(DIM_TEXT_COLOR))
            painter.drawText(
                QtCore.QRectF(
                    self.width() - value_width, 0,
                    value_width, self.height()
                ),
                QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter,
                f"{self._value}%",
            )
        painter.end()


class InstallItemWidget(QtWidgets.QWidget):
    """Tool title with install status and progress bar under them."""
    def __init__(
        self, install_item: InstallItem, parent: QtWidgets.QWidget
    ):
        super().__init__(parent)

        title_label = QtWidgets.QLabel(install_item.title, self)
        status_label = QtWidgets.QLabel(self)
        status_label.setAlignment(
            QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter
        )
        progress_bar = InstallProgressBar(self)

        layout = QtWidgets.QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setVerticalSpacing(4)
        layout.addWidget(title_label, 0, 0)
        layout.addWidget(status_label, 0, 1)
        layout.addWidget(progress_bar, 1, 0, 1, 2)
        layout.setColumnStretch(1, 1)

        self._install_item = install_item
        self._status_label = status_label
        self._progress_bar = progress_bar
        self._status = None

    def update_progress(self):
        item = self._install_item
        if item.failed:
            error = item.error
            self._set_status(error.message, FAILED_COLOR, error.detail)
            self._progress_bar.set_progress(100, FAILED_COLOR)

        elif item.success:
            self._set_status("Installed", SUCCESS_COLOR)
            self._progress_bar.set_progress(100, SUCCESS_COLOR)

        elif item.install_finished:
            self._set_status(
                "Failed: No working source",
                FAILED_COLOR,
                "None of the sources in the addon settings provided"
                " a working tool.\n\nPlease contact your administrator.",
            )
            self._progress_bar.set_progress(100, FAILED_COLOR)

        else:
            self._set_status(item.label, DIM_TEXT_COLOR)
            progress = item.progress
            if progress >= 0:
                self._progress_bar.set_progress(
                    progress, PROGRESS_COLOR, show_value=True
                )
            elif item.label == "Starting...":
                self._progress_bar.set_progress(0, PROGRESS_COLOR)
            else:
                self._progress_bar.set_progress(-1, PROGRESS_COLOR)

    def _set_status(self, text: str, color: str, tooltip: str = ""):
        status = (text, color, tooltip)
        if status == self._status:
            return
        self._status = status
        self._status_label.setText(text)
        self._status_label.setStyleSheet(f"color: {color};")
        self._status_label.setToolTip(tooltip)


class DownloadWindow(QtWidgets.QWidget):
    finished = QtCore.Signal()

    def __init__(
        self,
        controller: DownloadController,
        parent: QtWidgets.QWidget | None = None,
    ):
        super().__init__(parent=parent)

        self.setWindowTitle("Installing 3rd party dependencies")

        main_layout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(16)

        item_widgets = []
        for item in controller.install_items:
            item_widget = InstallItemWidget(item, self)
            item_widgets.append(item_widget)
            main_layout.addWidget(item_widget, 0)
        main_layout.addStretch(1)

        # Window closes automatically on success, button is shown on failure
        close_btn = QtWidgets.QPushButton("Close", self)
        close_btn.setVisible(False)
        btns_layout = QtWidgets.QHBoxLayout()
        btns_layout.setContentsMargins(0, 0, 0, 0)
        btns_layout.addStretch(1)
        btns_layout.addWidget(close_btn, 0)
        main_layout.addLayout(btns_layout, 0)

        close_btn.clicked.connect(self.close)

        timer = QtCore.QTimer()
        timer.setInterval(10)
        timer.timeout.connect(self._on_timer)

        self._close_btn = close_btn
        self._timer = timer
        self._controller = controller
        self._item_widgets = item_widgets
        self._first_show = True
        self._start_on_show = False

    def showEvent(self, event):
        super().showEvent(event)
        if self._first_show:
            self._first_show = False
            # Set stylesheet and resize
            self.setStyleSheet(style.load_stylesheet())
            self.resize(360, self.sizeHint().height())

        if self._start_on_show:
            self.start()

    def _update_progress(self):
        for widget in self._item_widgets:
            widget.update_progress()

    def _on_timer(self):
        if self._controller.install_finished:
            self._timer.stop()
            if self._controller.install_failed:
                self._close_btn.setVisible(True)
            else:
                self.finished.emit()
            return

        if not self._controller.install_started:
            self._controller.start_install()
            self._update_progress()
            return

        if self._controller.is_installing:
            self._update_progress()
            return

        self._controller.finish_install()
        self._update_progress()

    def start(self):
        if self._first_show:
            self._start_on_show = True
            return
        if self._controller.install_started:
            return
        self._timer.start()


def show_download_window(
    ffmpeg: bool,
    oiio: bool,
    parent: QtWidgets.QWidget | None = None,
) -> DownloadWindow:
    controller = DownloadController(ffmpeg, oiio)
    window = DownloadWindow(controller, parent=parent)
    window.show()
    window.start()
    return window
