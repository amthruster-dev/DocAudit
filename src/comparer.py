"""Classify each detected field as filled or missing by comparing the
target region's ink density against the blank and fully-completed
reference at the same location."""

import cv2
import numpy as np


class FieldStatus:
    def __init__(self, field, filled):
        self.field = field
        self.filled = filled


def _ink_ratio(gray_crop):
    """Fraction of dark pixels in a grayscale crop (proxy for handwriting/ink)."""
    if gray_crop.size == 0:
        return 0.0
    _, thresh = cv2.threshold(gray_crop, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return float(np.count_nonzero(thresh)) / thresh.size


def classify_fields(blank, filled_ref, target, fields, margin=0.35):
    """For each field, compare target's ink ratio to blank (empty baseline)
    and filled_ref (completed baseline). A field below the midpoint between
    the two is considered missing.
    """
    blank_gray = cv2.cvtColor(blank, cv2.COLOR_BGR2GRAY)
    filled_gray = cv2.cvtColor(filled_ref, cv2.COLOR_BGR2GRAY)
    target_gray = cv2.cvtColor(target, cv2.COLOR_BGR2GRAY)

    statuses = []
    for f in fields:
        x1, y1, x2, y2 = f.box
        x1, y1 = max(0, x1), max(0, y1)
        x2 = min(blank_gray.shape[1], x2)
        y2 = min(blank_gray.shape[0], y2)

        blank_ratio = _ink_ratio(blank_gray[y1:y2, x1:x2])
        filled_ratio = _ink_ratio(filled_gray[y1:y2, x1:x2])
        target_ratio = _ink_ratio(target_gray[y1:y2, x1:x2])

        # threshold sits between the empty and completed baselines
        threshold = blank_ratio + margin * max(filled_ratio - blank_ratio, 0.03)
        is_filled = target_ratio > threshold

        statuses.append(FieldStatus(f, is_filled))

    return statuses
