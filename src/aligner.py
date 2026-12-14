"""Align a photographed/scanned document to the blank template using
ORB feature matching + homography, so field positions line up despite
rotation, skew, or perspective differences from a phone photo."""

import cv2
import numpy as np


def align_image(reference, image, max_features=2000, good_match_percent=0.15):
    """Warp `image` so it matches the perspective of `reference`.

    Falls back to the original image if not enough good matches are found.
    """
    ref_gray = cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY)
    img_gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    orb = cv2.ORB_create(max_features)
    kp1, des1 = orb.detectAndCompute(img_gray, None)
    kp2, des2 = orb.detectAndCompute(ref_gray, None)

    if des1 is None or des2 is None:
        return _resize_to_match(image, reference)

    matcher = cv2.DescriptorMatcher_create(cv2.DESCRIPTOR_MATCHER_BRUTEFORCE_HAMMING)
    matches = matcher.match(des1, des2, None)
    matches = sorted(matches, key=lambda x: x.distance)

    num_good = max(int(len(matches) * good_match_percent), 10)
    matches = matches[:num_good]

    if len(matches) < 4:
        return _resize_to_match(image, reference)

    points1 = np.zeros((len(matches), 2), dtype=np.float32)
    points2 = np.zeros((len(matches), 2), dtype=np.float32)
    for i, m in enumerate(matches):
        points1[i] = kp1[m.queryIdx].pt
        points2[i] = kp2[m.trainIdx].pt

    h, mask = cv2.findHomography(points1, points2, cv2.RANSAC)
    if h is None:
        return _resize_to_match(image, reference)

    height, width = reference.shape[:2]
    aligned = cv2.warpPerspective(image, h, (width, height))
    return aligned


def _resize_to_match(image, reference):
    height, width = reference.shape[:2]
    return cv2.resize(image, (width, height))
