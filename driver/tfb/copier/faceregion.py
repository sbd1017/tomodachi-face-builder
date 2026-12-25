# Generated from driver/calibration/scripts/faceregion.py by tools/sync_copier.py: change that, then sync.
"""The face of a Mii picture as a solid region: face-coloured pixels joined to the middle of the face, its convex outline
(eyes, mouth, painted features and blush inside it). The chin's outline separates it from the neck, so a collar falls outside."""
import cv2
import numpy as np


def face_area(img: np.ndarray, centre=(214, 395), tol: float = 45.0) -> np.ndarray | None:
    f = img.astype(float)
    x, y = centre
    box = f[y - 20:y + 20, x - 25:x + 25].reshape(-1, 3)
    ref = np.median(box, axis=0)
    m = (np.abs(f - ref).sum(axis=2) < tol).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(m)
    near = lbl[y - 20:y + 20, x - 25:x + 25]
    ids, counts = np.unique(near[near > 0], return_counts=True)
    if not len(ids):
        return None
    keep = (lbl == ids[np.argmax(counts)]).astype(np.uint8)
    # the convex outline: fills the eyes, mouth and painted features, and blush that reaches the face's edge
    pts = cv2.findNonZero(keep)
    solid = np.zeros(keep.shape, np.uint8)
    cv2.fillConvexPoly(solid, cv2.convexHull(pts), 1)
    solid = solid.astype(bool)
    return solid if solid.sum() > 8000 else None
