"""
DocAudit - Document scanning and verification tool.

Compares a target scanned/photographed document against a blank template
and a fully-completed reference to detect which fields are missing, and
produces an annotated image marking incomplete areas in red rectangles.
"""

import sys
import os
import cv2
import numpy as np
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QFileDialog, QMessageBox, QFrame
)
from PyQt5.QtGui import QPixmap, QImage
from PyQt5.QtCore import Qt

from aligner import align_image
from field_detector import detect_fields
from comparer import classify_fields
from annotator import draw_missing_fields


class DropSlot(QFrame):
    """A labeled upload slot with preview and browse button."""

    def __init__(self, title):
        super().__init__()
        self.path = None
        self.setFrameShape(QFrame.StyledPanel)
        self.setMinimumSize(220, 220)

        layout = QVBoxLayout()
        self.title_label = QLabel(title)
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setStyleSheet("font-weight: bold;")

        self.preview = QLabel("No file selected")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(200, 150)
        self.preview.setStyleSheet("border: 1px dashed #999; color: #666;")

        self.browse_btn = QPushButton("Browse...")
        self.browse_btn.clicked.connect(self.browse)

        layout.addWidget(self.title_label)
        layout.addWidget(self.preview)
        layout.addWidget(self.browse_btn)
        self.setLayout(layout)

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select image", "",
            "Images (*.png *.jpg *.jpeg *.bmp *.tiff *.pdf)"
        )
        if path:
            self.set_path(path)

    def set_path(self, path):
        self.path = path
        pixmap = QPixmap(path)
        if not pixmap.isNull():
            self.preview.setPixmap(
                pixmap.scaled(200, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        else:
            self.preview.setText(os.path.basename(path))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("DocAudit")
        self.resize(800, 520)

        central = QWidget()
        root = QVBoxLayout()

        slots_layout = QHBoxLayout()
        self.blank_slot = DropSlot("Blank Template")
        self.filled_slot = DropSlot("Fully Completed Reference")
        self.target_slot = DropSlot("Document to Check")
        slots_layout.addWidget(self.blank_slot)
        slots_layout.addWidget(self.filled_slot)
        slots_layout.addWidget(self.target_slot)

        self.scan_btn = QPushButton("Scan")
        self.scan_btn.setMinimumHeight(40)
        self.scan_btn.clicked.connect(self.run_scan)

        self.result_label = QLabel("")
        self.result_label.setAlignment(Qt.AlignCenter)
        self.result_label.setWordWrap(True)

        self.result_preview = QLabel()
        self.result_preview.setAlignment(Qt.AlignCenter)
        self.result_preview.setMinimumHeight(220)

        self.download_btn = QPushButton("Download Annotated Image")
        self.download_btn.setEnabled(False)
        self.download_btn.clicked.connect(self.download_result)

        root.addLayout(slots_layout)
        root.addWidget(self.scan_btn)
        root.addWidget(self.result_label)
        root.addWidget(self.result_preview)
        root.addWidget(self.download_btn)

        central.setLayout(root)
        self.setCentralWidget(central)

        self._result_image = None

    def run_scan(self):
        if not (self.blank_slot.path and self.filled_slot.path and self.target_slot.path):
            QMessageBox.warning(self, "Missing files", "Please select all three documents.")
            return

        try:
            blank = cv2.imread(self.blank_slot.path)
            filled = cv2.imread(self.filled_slot.path)
            target = cv2.imread(self.target_slot.path)

            if blank is None or filled is None or target is None:
                raise ValueError("One or more images could not be read.")

            aligned_target = align_image(blank, target)
            aligned_filled = align_image(blank, filled)

            fields = detect_fields(blank)
            statuses = classify_fields(blank, aligned_filled, aligned_target, fields)

            annotated, missing_count = draw_missing_fields(aligned_target, statuses)
            self._result_image = annotated

            total = len(fields)
            if missing_count == 0:
                self.result_label.setText(f"Complete: all {total} fields appear filled.")
            else:
                self.result_label.setText(
                    f"Incomplete: {missing_count} of {total} fields appear missing (marked in red)."
                )

            self._show_preview(annotated)
            self.download_btn.setEnabled(True)

        except Exception as e:
            QMessageBox.critical(self, "Error", f"Scan failed: {e}")

    def _show_preview(self, cv_image):
        rgb = cv2.cvtColor(cv_image, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        qimg = QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(qimg)
        self.result_preview.setPixmap(
            pixmap.scaled(600, 400, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        )

    def download_result(self):
        if self._result_image is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save annotated image", "docaudit_result.png", "PNG Image (*.png)"
        )
        if path:
            cv2.imwrite(path, self._result_image)


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
