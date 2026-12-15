"""Evaluate paired views of a photo in a stable order."""
import hashlib

from PIL import ImageOps

from audit_body_damage import intersection_over_union


def paired_views(photo):
    mirror = ImageOps.mirror(photo)
    if hashlib.sha256(mirror.tobytes()).digest() < hashlib.sha256(photo.tobytes()).digest():
        return (mirror, photo), True
    return (photo, mirror), False


def mirror_box(box):
    left, top, right, bottom = box
    return [1 - right, top, 1 - left, bottom]


def box_area(box):
    return (box[2] - box[0]) * (box[3] - box[1])


def distinct_boxes(detections, overlap):
    """Keep the strongest box in each same-class cluster."""
    kept = []
    for kind, box, score in sorted(detections, key=lambda row: -row[2]):
        if all(kind != other or intersection_over_union(box, prior) < overlap for other, prior, _ in kept):
            kept.append((kind, box, score))
    return kept


def remove_group_boxes(detections):
    """Suppress a large wheel box when two distinct, well-contained boxes explain it."""
    smallest_first = sorted(detections, key=lambda row: box_area(row[1]))
    kept = []
    for candidate in smallest_first:
        _, box, _ = candidate
        area = box_area(box)
        contained = []
        for _, wheel, _ in kept:
            inner_area = box_area(wheel)
            if inner_area > 0.78 * area:
                continue
            overlap = (max(0, min(box[2], wheel[2]) - max(box[0], wheel[0])) *
                       max(0, min(box[3], wheel[3]) - max(box[1], wheel[1])))
            if overlap >= 0.90 * inner_area:
                contained.append(wheel)
        if not any(intersection_over_union(a, b) < 0.3 and box_area(a) + box_area(b) >= 0.65 * area
                   for index, a in enumerate(contained) for b in contained[index + 1:]):
            kept.append(candidate)
    return kept
