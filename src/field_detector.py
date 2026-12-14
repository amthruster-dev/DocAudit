"""Detect fillable field regions on the blank template.

Uses OpenCV contour detection to find line/box-shaped regions (underlines,
rectangles, checkboxes) that represent fields a person must fill in.
"""

import cv2
import numpy as np


class Field:
    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h

    @property
    def box(self):
        return (self.x, self.y, self.x + self.w, self.y + self.h)


def detect_fields(blank_image, min_width=40, min_height=12, max_height=120):
    """Find candidate field regions: horizontal lines/underlines and boxes.

    Returns a list of Field objects with pixel coordinates in blank_image space.
    """
    gray = cv2.cvtColor(blank_image, cv2.COLOR_BGR2GRAY)
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    # Detect long horizontal lines (underline-style fields)
    horizontal_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 1))
    detected_lines = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, horizontal_kernel, iterations=2)

    contours, _ = cv2.findContours(detected_lines, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    fields = []
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if w >= min_width:
            # expand upward slightly to capture text written above the line
            pad_top = 22
            fields.append(Field(x, max(0, y - pad_top), w, pad_top + h + 4))

    # Detect rectangular boxes (form fields drawn as boxes)
    contours2, hierarchy = cv2.findContours(thresh, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is not None:
        for c in contours2:
            x, y, w, h = cv2.boundingRect(c)
            if w >= min_width and min_height <= h <= max_height:
                area = w * h
                contour_area = cv2.contourArea(c)
                # roughly rectangular / hollow box
                if contour_area < area * 0.3:
                    fields.append(Field(x, y, w, h))

    fields = _merge_overlapping(fields)
    return fields


def _merge_overlapping(fields, iou_threshold=0.3):
    if not fields:
        return fields
    boxes = [f.box for f in fields]
    keep = []
    used = [False] * len(boxes)
    for i in range(len(boxes)):
        if used[i]:
            continue
        group = [i]
        for j in range(i + 1, len(boxes)):
            if used[j]:
                continue
            if _iou(boxes[i], boxes[j]) > iou_threshold:
                group.append(j)
                used[j] = True
        xs1 = [boxes[k][0] for k in group]
        ys1 = [boxes[k][1] for k in group]
        xs2 = [boxes[k][2] for k in group]
        ys2 = [boxes[k][3] for k in group]
        keep.append(Field(min(xs1), min(ys1), max(xs2) - min(xs1), max(ys2) - min(ys1)))
        used[i] = True
    return keep


def _iou(box1, box2):
    xa = max(box1[0], box2[0])
    ya = max(box1[1], box2[1])
    xb = min(box1[2], box2[2])
    yb = min(box1[3], box2[3])
    inter = max(0, xb - xa) * max(0, yb - ya)
    area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
    area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
    union = area1 + area2 - inter
    return inter / union if union > 0 else 0
