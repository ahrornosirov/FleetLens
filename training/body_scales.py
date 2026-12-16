"""Fuse repeated body detections in the coordinate system of the first view."""
from audit_body_damage import intersection_over_union
from photo_orientation import mirror_box

SIZES = (384, 512, 640, 768)
RAW_THRESHOLD = .10


def clusters(by_size, size):
    """Group same-class regions. Each size and orientation has at most one vote."""
    candidates = []
    for scale in SIZES:
        for reflected, boxes in enumerate(by_size[scale]):
            for kind, box, confidence in boxes:
                candidates.append((kind, mirror_box(box) if reflected else box,
                                   confidence, scale, reflected))
    groups = []
    for kind, box, score, scale, reflected in sorted(candidates, key=lambda x: -x[2]):
        matches = [(intersection_over_union(box, group['box']), i)
                   for i, group in enumerate(groups) if group['kind'] == kind]
        overlap, index = max(matches, default=(0, -1))
        if overlap < .40:
            group = dict(kind=kind, box=box, votes={}, total=0.)
            groups.append(group)
        else:
            group = groups[index]
        vote = scale, reflected
        if vote in group['votes']:
            continue
        group['votes'][vote] = score
        total = group['total']
        group['box'] = [(x * total + y * score)/(total + score)
                        for x, y in zip(group['box'], box)]
        group['total'] += score
    width, height = size
    result = []
    for group in groups:
        box, votes = group['box'], group['votes']
        scales = len({s for s, _ in votes})
        if scales < 2:
            continue
        h = box[3] - box[1]
        if (group['kind'] == 0 and h >= .12 and h * height >= 4 * (box[2]-box[0]) * width
                and len({r for _, r in votes}) < 2):
            continue
        # A ranking score, not a calibrated probability of damage.
        score = group['total'] / len(votes) * (.5 + .5 * len(votes)/(2*len(SIZES)))
        result.append((group['kind'], box, score, scales, len(votes)))
    return sorted(result, key=lambda x: -x[2])


def select(regions, thresholds):
    return [(cls, box, score) for cls, box, score, _, _ in regions if score >= thresholds[cls]][:20]


SCRATCH_THRESHOLD = .21


def repeating_detail(box, regions):
    """Flag tiny cues in a row of similar marks for review, without dropping them."""
    x, y, r, b = box
    width, height = r-x, b-y
    if max(width, height) > .035:
        return False
    cx, cy = (x+r)/2, (y+b)/2
    positions = []
    for kind, (l,t,right,bottom), _, _, _ in regions:
        if kind != 0 or not (.4*width <= right-l <= 2.5*width and .4*height <= bottom-t <= 2.5*height):
            continue
        dx, dy = (l+right)/2-cx, (t+bottom)/2-cy
        if abs(dx) >= 2*width and abs(dy) <= max(height, .12*abs(dx)):
            positions.append(dx)
    return any(abs(a-b) >= 2*width for i,a in enumerate(positions) for b in positions[i+1:])


def scratch_review(regions, paired, flipped):
    """Combine the four-scale scratch policy and unchanged paired 512px dent policy."""
    def original(box):
        return mirror_box(box) if flipped else box

    scratches = [
        dict(kind='body_scratch', box=original(box), confidence=score, scales=scales,
             views=views, repeating_detail=repeating_detail(box, regions))
        for kind, box, score, scales, views in regions if kind == 0 and score >= SCRATCH_THRESHOLD
    ][:20]
    dents = [dict(kind='body_dent', box=original(box), confidence=score)
             for kind, box, score in paired if kind == 1]
    return scratches + dents
