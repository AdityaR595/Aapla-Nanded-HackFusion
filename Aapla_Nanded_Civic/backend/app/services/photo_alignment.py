"""Bounded OpenCV comparison for evidence already validated by the attachment service."""

import cv2
import numpy as np

MAX_SIDE = 640


def _grayscale(data: bytes):
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None:
        return None
    height, width = image.shape
    if max(height, width) > MAX_SIDE:
        scale = MAX_SIDE / max(height, width)
        image = cv2.resize(image, (max(1, round(width * scale)), max(1, round(height * scale))),
                           interpolation=cv2.INTER_AREA)
    return image


def compare(before_bytes: bytes, after_bytes: bytes) -> str:
    """Align shared scene features and report pixel changes within the overlap."""
    before, after = _grayscale(before_bytes), _grayscale(after_bytes)
    if before is None or after is None:
        return "OpenCV could not read both photos for alignment."

    detector = cv2.ORB_create(nfeatures=1200)
    before_points, before_descriptors = detector.detectAndCompute(before, None)
    after_points, after_descriptors = detector.detectAndCompute(after, None)
    no_alignment = "OpenCV could not reliably align the photos. Compare both views manually."
    if before_descriptors is None or after_descriptors is None:
        return no_alignment

    matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
    forward = matcher.knnMatch(after_descriptors, before_descriptors, k=2)
    reverse = matcher.knnMatch(before_descriptors, after_descriptors, k=2)

    def confident(pairs):
        return [pair[0] for pair in pairs if len(pair) == 2 and pair[0].distance < 0.75 * pair[1].distance]

    back_links = {(m.trainIdx, m.queryIdx) for m in confident(reverse)}
    matches = [m for m in confident(forward) if (m.queryIdx, m.trainIdx) in back_links]
    if len(matches) < 12:
        return no_alignment

    source = np.float32([after_points[m.queryIdx].pt for m in matches])
    target = np.float32([before_points[m.trainIdx].pt for m in matches])
    transform, inliers = cv2.estimateAffinePartial2D(source, target, method=cv2.RANSAC,
                                                      ransacReprojThreshold=3, maxIters=1500)
    if transform is None or inliers is None:
        return no_alignment
    accepted = inliers.ravel().astype(bool)
    if accepted.sum() < 12 or accepted.mean() < 0.55:
        return no_alignment

    height, width = before.shape
    spread = cv2.contourArea(cv2.convexHull(target[accepted]))
    scale = float(np.hypot(transform[0, 0], transform[1, 0]))
    if spread < height * width * 0.04 or not 0.5 <= scale <= 2:
        return no_alignment

    aligned = cv2.warpAffine(after, transform, (width, height))
    mask = cv2.warpAffine(np.full(after.shape, 255, dtype=np.uint8), transform, (width, height),
                          flags=cv2.INTER_NEAREST)
    overlap = cv2.erode(mask, np.ones((5, 5), dtype=np.uint8), borderType=cv2.BORDER_CONSTANT,
                        borderValue=0) == 255
    if overlap.mean() < 0.5:
        return no_alignment

    reference = cv2.GaussianBlur(before, (5, 5), 0)
    observed = cv2.GaussianBlur(aligned, (5, 5), 0)
    difference = observed[overlap].astype(np.float32) - reference[overlap]
    change = float((np.abs(difference - np.median(difference)) > 30).mean())
    return (f"OpenCV aligned shared features. Significant brightness differences cover {change:.0%} "
            "of the overlapping area. Review the scene and lighting before accepting the evidence.")

