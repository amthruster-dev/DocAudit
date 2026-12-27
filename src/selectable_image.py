"""A QLabel that shows an image and lets the user draw one or more
rectangles on it with the mouse, for manual region selection."""

from PyQt5.QtWidgets import QLabel
from PyQt5.QtGui import QPixmap, QPainter, QPen, QColor
from PyQt5.QtCore import Qt, QRect, QPoint


class SelectableImageLabel(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(300, 300)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("border: 1px dashed #999;")

        self._orig_pixmap = None          # full-resolution source pixmap
        self._orig_size = None            # (w, h) of the source image
        self._display_rect = QRect()      # where the scaled pixmap is drawn within the label
        self._scale = 1.0

        self.selection_enabled = False
        self._rects = []                  # list of QRect, in ORIGINAL image coordinates
        self._drag_start = None
        self._drag_current = None

    # ---- loading ----

    def set_image_path(self, path):
        pixmap = QPixmap(path)
        self.set_pixmap_source(pixmap)

    def set_pixmap_source(self, pixmap: QPixmap):
        self._orig_pixmap = pixmap
        self._orig_size = (pixmap.width(), pixmap.height())
        self._rects = []
        self._drag_start = None
        self._drag_current = None
        self._update_display()

    def clear_selection(self):
        self._rects = []
        self.update()

    def get_selection_rects(self):
        """Returns list of (x, y, w, h) in ORIGINAL image pixel coordinates."""
        return [(r.x(), r.y(), r.width(), r.height()) for r in self._rects if r.width() > 2 and r.height() > 2]

    def set_selection_mode(self, enabled: bool):
        self.selection_enabled = enabled
        self.setCursor(Qt.CrossCursor if enabled else Qt.ArrowCursor)

    # ---- layout / scaling ----

    def resizeEvent(self, event):
        self._update_display()
        super().resizeEvent(event)

    def _update_display(self):
        if self._orig_pixmap is None or self._orig_pixmap.isNull():
            self.setPixmap(QPixmap())
            return
        label_size = self.size()
        scaled = self._orig_pixmap.scaled(
            label_size, Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self._scale = scaled.width() / max(self._orig_pixmap.width(), 1)
        x_off = (label_size.width() - scaled.width()) // 2
        y_off = (label_size.height() - scaled.height()) // 2
        self._display_rect = QRect(x_off, y_off, scaled.width(), scaled.height())
        self.setPixmap(scaled)
        self.update()

    def _to_original(self, pos: QPoint):
        """Map a widget-space point to original-image pixel coordinates, clamped."""
        if self._scale == 0:
            return QPoint(0, 0)
        x = (pos.x() - self._display_rect.x()) / self._scale
        y = (pos.y() - self._display_rect.y()) / self._scale
        w, h = self._orig_size or (0, 0)
        x = max(0, min(w, x))
        y = max(0, min(h, y))
        return QPoint(int(x), int(y))

    # ---- mouse handling ----

    def mousePressEvent(self, event):
        if self.selection_enabled and self._orig_pixmap is not None:
            self._drag_start = self._to_original(event.pos())
            self._drag_current = self._drag_start
            self.update()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.selection_enabled and self._drag_start is not None:
            self._drag_current = self._to_original(event.pos())
            self.update()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.selection_enabled and self._drag_start is not None:
            self._drag_current = self._to_original(event.pos())
            rect = QRect(self._drag_start, self._drag_current).normalized()
            if rect.width() > 2 and rect.height() > 2:
                self._rects.append(rect)
            self._drag_start = None
            self._drag_current = None
            self.update()
        else:
            super().mouseReleaseEvent(event)

    # ---- painting ----

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._orig_pixmap is None:
            return

        painter = QPainter(self)
        pen = QPen(QColor(220, 30, 30))
        pen.setWidth(2)
        painter.setPen(pen)

        for rect in self._rects:
            painter.drawRect(self._to_widget_rect(rect))

        if self.selection_enabled and self._drag_start is not None and self._drag_current is not None:
            drag_rect = QRect(self._drag_start, self._drag_current).normalized()
            painter.drawRect(self._to_widget_rect(drag_rect))

        painter.end()

    def _to_widget_rect(self, rect: QRect) -> QRect:
        x = self._display_rect.x() + rect.x() * self._scale
        y = self._display_rect.y() + rect.y() * self._scale
        w = rect.width() * self._scale
        h = rect.height() * self._scale
        return QRect(int(x), int(y), int(w), int(h))
