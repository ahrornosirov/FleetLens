"""Reviewer-assigned photo views for one draft pilot configuration."""

LEGACY_PROFILE = 'two_axle_straight_v1'
PROFILE = 'two_axle_straight_v2'
PROFILE_LABEL = 'Two-axle straight truck · draft'
# One primary view per photo. Left and right are from the driver's seat.
VIEWS = {
    'left_front_tire': ('Left-front tire', 'tires_wheels', 'Photograph the left-front tire up close with the visible tread and sidewall in focus.'),
    'right_front_tire': ('Right-front tire', 'tires_wheels', 'Photograph the right-front tire up close with the visible tread and sidewall in focus.'),
    'left_rear_outer_tire': ('Left-rear outer tire', 'tires_wheels', 'Take a clear close-up of the outer tire on the left of the rear axle.'),
    'right_rear_outer_tire': ('Right-rear outer tire', 'tires_wheels', 'Take a clear close-up of the outer tire on the right of the rear axle.'),
    'left_body': ('Left body panel', 'body_panels', 'Photograph the left body panel with the visible panel surface in frame.'),
    'right_body': ('Right body panel', 'body_panels', 'Photograph the right body panel with the visible panel surface in frame.'),
    'front_lights': ('Front light housings', 'lights_reflectors', 'Take a front view showing the light housings clearly.'),
    'rear_lights': ('Rear light housings', 'lights_reflectors', 'Take a rear view showing the light housings clearly.'),
    'left_mirror': ('Left mirror', 'mirrors_glass', 'Photograph the left mirror with its glass and housing in focus.'),
    'right_mirror': ('Right mirror', 'mirrors_glass', 'Photograph the right mirror with its glass and housing in focus.'),
}


PROFILES = {
    LEGACY_PROFILE: VIEWS,
    PROFILE: {**VIEWS, 'windshield': ('Windshield', 'mirrors_glass',
              'Take a close view of the windshield from an angle with less glare. Include the area of concern.')},
}


def summarize(photos, requests, profile):
    items = []
    for key, (label, component, guide) in PROFILES[profile].items():
        evidence = [p for p in photos if p['view_key'] == key]
        findings = {p['finding'] for p in evidence}
        if findings.intersection({'possible_defect', 'no_visible_issue'}):
            status = 'reviewed_view'
        elif 'unreviewed' in findings:
            status = 'pending_review'
        elif findings & {'recapture', 'unassessable'}:
            status = 'retake'
        else:
            status = 'missing'
        instruction = requests.get(key)
        items.append(dict(key=key, label=label, component=component, guide=guide, status=status,
                          photo_ids=[p['id'] for p in evidence], instruction=instruction,
                          request_status=('satisfied' if status == 'reviewed_view' else 'open') if instruction else None))
    return dict(profile=profile, label=PROFILE_LABEL, provisional=True, items=items)
