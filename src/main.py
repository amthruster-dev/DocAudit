"""
DocAudit - Document scanning and verification tool.

Keeps a library of known document types (blank + fully-completed reference
images). When you upload a new scan, DocAudit recognizes which document type
it is and checks it against that stored reference, marking incomplete areas
in red rectangles on a downloadable copy.
"""

import sys
import os
import cv2
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QFileDialog, QMessageBox, QFrame, QTabWidget,
    QListWidget, QListWidgetItem, QInputDialog, QLineEdit
)
from PyQt5.QtGui import QPixmap, QImage
from PyQt5.QtCore import Qt

from aligner import align_image
from field_detector import detect_fields, Field
from comparer import classify_fields
from annotator import draw_missing_fields
from library import DocumentLibrary
from selectable_image import SelectableImageLabel


class ImageSlot(QFrame):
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
            "Images (*.png *.jpg *.jpeg *.bmp *.tiff)"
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


class CheckTab(QWidget):
    """Upload a scan; DocAudit matches it to a known document type and checks it.

    Two modes:
      - Auto Scan: automatically detects all fillable fields on the page.
      - Manual Scan: you draw one or more rectangles on the uploaded page
        yourself, and only those highlighted areas are checked.
    """

    def __init__(self, library: DocumentLibrary):
        super().__init__()
        self.library = library
        self._result_image = None
        self._target_path = None
        self._matched_entry = None
        self._aligned_target = None   # target warped into the matched template's coordinate space
        self.mode = "auto"  # "auto" or "manual"

        root = QVBoxLayout()

        # --- file picker ---
        file_row = QHBoxLayout()
        self.browse_btn = QPushButton("Browse for Document to Check...")
        self.browse_btn.clicked.connect(self.browse_target)
        self.file_label = QLabel("No file selected")
        file_row.addWidget(self.browse_btn)
        file_row.addWidget(self.file_label, 1)
        root.addLayout(file_row)

        # --- mode toggle ---
        mode_row = QHBoxLayout()
        self.auto_btn = QPushButton("Auto Scan")
        self.manual_btn = QPushButton("Manual Scan")
        self.auto_btn.setCheckable(True)
        self.manual_btn.setCheckable(True)
        self.auto_btn.setChecked(True)
        self.auto_btn.clicked.connect(lambda: self.set_mode("auto"))
        self.manual_btn.clicked.connect(lambda: self.set_mode("manual"))
        mode_row.addWidget(self.auto_btn)
        mode_row.addWidget(self.manual_btn)
        root.addLayout(mode_row)

        self.mode_help = QLabel(
            "Auto Scan checks every field DocAudit detects on the page."
        )
        self.mode_help.setWordWrap(True)
        root.addWidget(self.mode_help)

        # --- manual selection canvas (only used in manual mode) ---
        self.selection_image = SelectableImageLabel()
        self.selection_image.setVisible(False)
        root.addWidget(self.selection_image, 1)

        manual_controls = QHBoxLayout()
        self.clear_selection_btn = QPushButton("Clear Highlighted Areas")
        self.clear_selection_btn.clicked.connect(self.selection_image.clear_selection)
        self.clear_selection_btn.setVisible(False)
        manual_controls.addWidget(self.clear_selection_btn)
        root.addLayout(manual_controls)

        self.scan_btn = QPushButton("Scan")
        self.scan_btn.setMinimumHeight(40)
        self.scan_btn.clicked.connect(self.run_scan)
        root.addWidget(self.scan_btn)

        self.match_label = QLabel("")
        self.match_label.setAlignment(Qt.AlignCenter)
        root.addWidget(self.match_label)

        self.result_label = QLabel("")
        self.result_label.setAlignment(Qt.AlignCenter)
        self.result_label.setWordWrap(True)
        root.addWidget(self.result_label)

        self.result_preview = QLabel()
        self.result_preview.setAlignment(Qt.AlignCenter)
        self.result_preview.setMinimumHeight(220)
        root.addWidget(self.result_preview)

        self.download_btn = QPushButton("Download Annotated Image")
        self.download_btn.setEnabled(False)
        self.download_btn.clicked.connect(self.download_result)
        root.addWidget(self.download_btn)

        self.setLayout(root)

    # ---- mode / file handling ----

    def set_mode(self, mode):
        self.mode = mode
        self.auto_btn.setChecked(mode == "auto")
        self.manual_btn.setChecked(mode == "manual")

        manual = mode == "manual"
        self.selection_image.setVisible(manual and self._target_path is not None)
        self.clear_selection_btn.setVisible(manual)
        self.selection_image.set_selection_mode(manual)

        if manual:
            self.mode_help.setText(
                "Manual Scan: click and drag on the page below to highlight one or more "
                "areas to check. Only the highlighted areas are evaluated."
            )
        else:
            self.mode_help.setText("Auto Scan checks every field DocAudit detects on the page.")

    def browse_target(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select image", "",
            "Images (*.png *.jpg *.jpeg *.bmp *.tiff)"
        )
        if path:
            self._target_path = path
            self.file_label.setText(os.path.basename(path))
            self._matched_entry = None
            self._aligned_target = None

            target = cv2.imread(path)
            if target is None:
                QMessageBox.critical(self, "Error", "Could not read the selected image.")
                return

            entry, distance = self.library.match(target)
            if entry is None:
                self.match_label.setText("No match found in library yet.")
                self.selection_image.set_image_path(path)
            else:
                self._matched_entry = entry
                self.match_label.setText(f"Matched to: {entry.name}")
                blank = cv2.imread(entry.blank_path)
                self._aligned_target = align_image(blank, target)
                self.selection_image.set_pixmap_source(self._cv_to_pixmap(self._aligned_target))

            self.selection_image.setVisible(self.mode == "manual")

    # ---- scanning ----

    def run_scan(self):
        if not self._target_path:
            QMessageBox.warning(self, "Missing file", "Please select a document to check.")
            return

        if self.mode == "manual" and not self.selection_image.get_selection_rects():
            QMessageBox.warning(
                self, "No areas highlighted",
                "Click and drag on the page to highlight at least one area to check."
            )
            return

        entry = self._matched_entry
        if entry is None:
            QMessageBox.information(
                self, "Unknown document",
                "This doesn't match any document type in your library yet.\n"
                "Add it first in the \"Document Library\" tab (blank + fully completed version)."
            )
            self.result_label.setText("")
            self.result_preview.clear()
            self.download_btn.setEnabled(False)
            return

        try:
            blank = cv2.imread(entry.blank_path)
            filled = cv2.imread(entry.filled_path)

            aligned_target = self._aligned_target
            aligned_filled = align_image(blank, filled)

            if self.mode == "manual":
                # Selections were drawn directly on the aligned target preview,
                # so they're already in the right coordinate space.
                fields = [Field(x, y, w, h) for (x, y, w, h) in self.selection_image.get_selection_rects()]
            else:
                fields = detect_fields(blank)

            statuses = classify_fields(blank, aligned_filled, aligned_target, fields)

            annotated, missing_count = draw_missing_fields(aligned_target, statuses)
            self._result_image = annotated

            total = len(fields)
            noun = "highlighted area" if self.mode == "manual" else "field"
            noun_plural = noun + "s" if total != 1 else noun
            if missing_count == 0:
                self.result_label.setText(f"Complete: all {total} {noun_plural} appear filled.")
            else:
                self.result_label.setText(
                    f"Incomplete: {missing_count} of {total} {noun_plural} appear missing (marked in red)."
                )

            self._show_preview(annotated)
            self.download_btn.setEnabled(True)

        except Exception as e:
            QMessageBox.critical(self, "Error", f"Scan failed: {e}")

    def _cv_to_pixmap(self, cv_image):
        rgb = cv2.cvtColor(cv_image, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        qimg = QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888).copy()
        return QPixmap.fromImage(qimg)

    def _show_preview(self, cv_image):
        self.result_preview.setPixmap(
            self._cv_to_pixmap(cv_image).scaled(600, 400, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        )

    def download_result(self):
        if self._result_image is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save annotated image", "docaudit_result.png", "PNG Image (*.png)"
        )
        if path:
            cv2.imwrite(path, self._result_image)


class LibraryTab(QWidget):
    """Add, view and remove known document types (blank + filled reference)."""

    def __init__(self, library: DocumentLibrary):
        super().__init__()
        self.library = library

        root = QHBoxLayout()

        left = QVBoxLayout()
        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self._on_select)
        left.addWidget(QLabel("Stored document types:"))
        left.addWidget(self.list_widget)

        self.remove_btn = QPushButton("Remove Selected")
        self.remove_btn.clicked.connect(self.remove_selected)
        left.addWidget(self.remove_btn)

        right = QVBoxLayout()
        slots = QHBoxLayout()
        self.blank_slot = ImageSlot("Blank Template")
        self.filled_slot = ImageSlot("Fully Completed Reference")
        slots.addWidget(self.blank_slot)
        slots.addWidget(self.filled_slot)
        right.addLayout(slots)

        self.add_btn = QPushButton("Add to Library")
        self.add_btn.setMinimumHeight(40)
        self.add_btn.clicked.connect(self.add_document)
        right.addWidget(self.add_btn)

        self.preview_label = QLabel()
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setMinimumHeight(200)
        right.addWidget(self.preview_label)

        root.addLayout(left, 1)
        root.addLayout(right, 2)
        self.setLayout(root)

        self.refresh_list()

    def refresh_list(self):
        self.list_widget.clear()
        for entry in self.library.list_documents():
            item = QListWidgetItem(entry.name)
            item.setData(Qt.UserRole, entry.doc_id)
            self.list_widget.addItem(item)

    def _on_select(self, current, previous):
        if current is None:
            self.preview_label.clear()
            return
        doc_id = current.data(Qt.UserRole)
        entry = self.library.get(doc_id)
        if entry:
            pixmap = QPixmap(entry.blank_path)
            self.preview_label.setPixmap(
                pixmap.scaled(300, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )

    def add_document(self):
        if not (self.blank_slot.path and self.filled_slot.path):
            QMessageBox.warning(
                self, "Missing files",
                "Select both a blank template and a fully completed reference."
            )
            return

        name, ok = QInputDialog.getText(
            self, "Document name", "Name this document type:",
            QLineEdit.Normal, "Untitled Document"
        )
        if not ok or not name.strip():
            return

        try:
            self.library.add_document(name.strip(), self.blank_slot.path, self.filled_slot.path)
            self.refresh_list()
            QMessageBox.information(self, "Saved", f"\"{name}\" added to your document library.")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not save document: {e}")

    def remove_selected(self):
        item = self.list_widget.currentItem()
        if item is None:
            return
        doc_id = item.data(Qt.UserRole)
        entry = self.library.get(doc_id)
        name = entry.name if entry else "this document"
        confirm = QMessageBox.question(
            self, "Remove document",
            f"Remove \"{name}\" from the library? This deletes its stored images."
        )
        if confirm == QMessageBox.Yes:
            self.library.remove_document(doc_id)
            self.refresh_list()
            self.preview_label.clear()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("DocAudit")
        self.resize(900, 560)

        self.library = DocumentLibrary()

        tabs = QTabWidget()
        self.check_tab = CheckTab(self.library)
        self.library_tab = LibraryTab(self.library)
        tabs.addTab(self.check_tab, "Check a Scan")
        tabs.addTab(self.library_tab, "Document Library")

        self.setCentralWidget(tabs)


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
