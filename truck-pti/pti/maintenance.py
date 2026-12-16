"""Build the reviewer-facing summary from saved evidence."""
from . import body_check

REVIEW_ACTIONS = {
    'unreviewed': 'Record a reviewer finding.',
    'no_visible_issue': 'No visible issue recorded in this view.',
    'possible_defect': 'Refer the visible concern to maintenance.',
    'unassessable': 'Request a clearer view of the component.',
    'recapture': 'Request another photo.',
}


def evidence_summary(photos, view_checklist, components):
    views = {item['key']: item for item in view_checklist['items']} if view_checklist else {}
    evidence, follow_ups = [], []
    for photo in photos:
        view = views.get(photo['view_key'], {})
        component = photo['component']
        finding = photo['finding']
        tire = photo['tire_check'] if component == 'tires_wheels' else None
        body = photo['body_check']
        cues = []
        if tire:
            for number, area in enumerate(tire['tires'], 1):
                if area['status'] == 'possible_damage':
                    full = tire.get('region_source') == 'reviewer_confirmed_closeup'
                    cues.append(dict(source='tire', label='Whole tire photo' if full else f'Tire area {number}',
                                     box=area['box'], score=area['score'],
                                     action='Review the full close-up. No defect location was predicted.'
                                     if full else 'Inspect the highlighted tire surface.'))
        if body:
            for number, detection in enumerate(body['detections'], 1):
                label = body_check.LABELS[detection['kind']]
                cues.append(dict(source='body', label=f'{label} {number}', box=detection['box'],
                                 score=detection['confidence'],
                                 action='Check the repeating pattern for rivets or fasteners.'
                                 if detection.get('repeating_detail') else 'Review the experimental box on the photo.'))
        vision = photo.get('vision_observation')
        # Tires and panels have trained detectors; there the AI text stays an informational note.
        if isinstance(vision, dict) and component not in ('tires_wheels', 'body_panels'):
            for item in vision.get('visible_defects') or []:
                where = f" ({item['where']})" if item.get('where') else ''
                cues.append(dict(source='ai', label='AI noted: ' + item['what'] + where, box=None, score=None,
                                 action='Fleet to verify the AI note on the photo.'))
        incomplete = bool(tire and (tire['status']=='insufficient' or
                          any(t['status']=='insufficient' for t in tire['tires'])))
        automatic_status = {'queued':'awaiting_analysis','uncertain':'unclear_view',
                            'retake':'retake_suggested','unavailable':'screening_unavailable'}.get(photo.get('auto_state'))
        if automatic_status and not (tire or body):
            screen = automatic_status
        elif component and component not in ('tires_wheels', 'body_panels'):
            screen = 'manual_review'
        elif cues:
            screen = 'candidate_found'
        elif incomplete:
            screen = 'insufficient_for_model'
        elif body or tire and tire['status'] == 'completed':
            screen = 'no_model_alert'
        else:
            screen = 'not_run'
        evidence.append(dict(photo_id=photo['id'], filename=photo['original_name'], photo_url=photo['url'],
                             component=components.get(component, 'Unassigned'), view=view.get('label'),
                             reviewer_finding=finding, reviewer_notes=photo['notes'],
                             suggested_action=REVIEW_ACTIONS[finding], model_status=screen,
                             incomplete_tire_check=incomplete, model_cues=cues, quality_flags=photo['quality']['flags']))
        view_handles_retake = view.get('status') == 'reviewed_view' or view.get('request_status') == 'open'
        if finding in ('unassessable', 'recapture') and not view_handles_retake:
            follow_ups.append(dict(kind='retake', photo_ids=[photo['id']], view_key=photo['view_key'],
                                   label=view.get('label', photo['original_name']),
                                   instruction=REVIEW_ACTIONS[finding]))
    for view in views.values():
        if view['request_status'] == 'open' or view['status'] == 'missing':
            follow_ups.append(dict(kind='view_request' if view['request_status'] == 'open' else 'missing_view',
                                   photo_ids=view['photo_ids'], view_key=view['key'], label=view['label'],
                                   instruction=view['instruction'] or view['guide']))
    return dict(
        evidence=evidence,
        follow_ups=follow_ups,
        concerns=sum(row['reviewer_finding'] == 'possible_defect' for row in evidence),
        insufficient_photos=sum(row['incomplete_tire_check'] for row in evidence),
        model_cue_photos=sum(bool(row['model_cues']) for row in evidence),
    )
