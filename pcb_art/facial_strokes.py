"""Locate the nose tip and mouth strokes in the original image."""

import cv2
import numpy as np
from skimage.morphology import skeletonize

from .styleanime import PART_NAMES


def nose_and_mouth_strokes(rgb, parts):
    """Use StyleAnime to limit the search and local dark strokes to draw the details."""
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    dark = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel) >= 8
    neighborhood = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))

    nose = (parts == PART_NAMES.index('nose')).astype(np.uint8)
    nose_signal = dark & cv2.dilate(nose, neighborhood).astype(bool)
    contours, _ = cv2.findContours(nose_signal.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    spots = [spot for spot in contours if 3 <= cv2.contourArea(spot) <= 150]
    if spots:
        stroke = np.zeros_like(gray)
        cv2.drawContours(stroke, [max(spots, key=cv2.contourArea)], -1, 1, cv2.FILLED)
        yield 'nose', stroke.astype(bool)

    lip_ids = [PART_NAMES.index(name) for name in ('mouth', 'u_lip', 'l_lip')]
    mouth = np.isin(parts, lip_ids).astype(np.uint8)
    mouth_signal = dark & cv2.dilate(mouth, neighborhood).astype(bool)
    _, components, stats, _ = cv2.connectedComponentsWithStats(mouth_signal.astype(np.uint8), connectivity=8)
    keep = stats[:, cv2.CC_STAT_AREA] >= 3
    keep[0] = False
    mouth_stroke = skeletonize(keep[components])
    if mouth_stroke.any():
        yield 'mouth', mouth_stroke
