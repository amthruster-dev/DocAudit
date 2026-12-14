"""Draw red rectangles over fields classified as missing/incomplete."""

import cv2


def draw_missing_fields(image, statuses, color=(0, 0, 255), thickness=3):
    """Returns (annotated_image_copy, missing_count)."""
    annotated = image.copy()
    missing_count = 0

    for status in statuses:
        if not status.filled:
            x1, y1, x2, y2 = status.field.box
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, thickness)
            missing_count += 1

    return annotated, missing_count
