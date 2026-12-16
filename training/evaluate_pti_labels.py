"""Score FleetLens suggestions against the reviewer labels from the PTI label desk.

    python3 training/evaluate_pti_labels.py            # writes data/pti_nov23/evaluation_v1.{md,json}

Measures (photos labeled "Can't tell" are left out of the defect metrics):
  * part recognition: CLIP router, Qwen AI inspector, and the combined FleetLens choice
  * photo-level damage alerts: trained detectors vs. Qwen's defect notes
  * box localisation: share of labeled defects that a detector box covers
  * photo quality: retake hints vs. photos labeled anything but "good"
"""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP_PARTS = {'tires_wheels', 'body_panels', 'lights_reflectors', 'mirrors_glass', 'air_connections',
             'electrical', 'landing_gear'}
DETECTOR_PARTS = {'tires_wheels', 'body_panels'}


def load_labels(database):
    with closing(sqlite3.connect(database)) as db:
        return {p: json.loads(d) for p, d in db.execute('SELECT photo, document FROM labels')}


def fleetlens_part(s):
    """The component FleetLens ends up using: CLIP when it routed, otherwise the AI inspector's app part."""
    if s.get('component'):
        return s['component']
    vision = (s.get('vision') or {}).get('component')
    return vision if vision in APP_PARTS else ''


def covered(label_box, model_boxes, need=0.3):
    """A labeled defect counts as found when a model box covers at least `need` of its area."""
    lx1, ly1, lx2, ly2 = label_box
    area = (lx2 - lx1) * (ly2 - ly1)
    for b in model_boxes:
        x1, y1, x2, y2 = b['box']
        inter = max(0, min(x2, lx2) - max(x1, lx1)) * max(0, min(y2, ly2) - max(y1, ly1))
        if area and inter / area >= need:
            return True
    return False


def rate(n, d):
    return None if d == 0 else round(n / d, 3)


def confusion(pairs):
    """pairs: list of (predicted_alert, labeled_defect)."""
    tp = sum(p and t for p, t in pairs)
    fp = sum(p and not t for p, t in pairs)
    fn = sum(t and not p for p, t in pairs)
    tn = sum(not p and not t for p, t in pairs)
    return dict(photos=len(pairs), true_alerts=tp, false_alerts=fp, missed=fn, correct_clear=tn,
                recall=rate(tp, tp + fn), precision=rate(tp, tp + fp), false_alert_rate=rate(fp, fp + tn))


def evaluate(labels, suggestions):
    rows = [(p, labels[p], suggestions[p]) for p in sorted(labels) if p in suggestions]
    out = dict(labeled=len(labels), scored=len(rows), missing_suggestions=sorted(set(labels) - set(suggestions)))

    # Part recognition
    clip_routed = [(s['component'], l['component']) for _, l, s in rows if s.get('component')]
    vision_parts = [((s.get('vision') or {}).get('component'), l['component']) for _, l, s in rows
                    if (s.get('vision') or {}).get('component')]
    final = [(fleetlens_part(s), l['component']) for _, l, s in rows]
    out['parts'] = dict(
        clip_routed=len(clip_routed), clip_abstained=len(rows) - len(clip_routed),
        clip_accuracy_when_routed=rate(sum(a == b for a, b in clip_routed), len(clip_routed)),
        vision_accuracy=rate(sum(a == b for a, b in vision_parts), len(vision_parts)),
        fleetlens_labeled=sum(bool(a) for a, _ in final),
        fleetlens_accuracy_when_labeled=rate(sum(a == b for a, b in final if a), sum(bool(a) for a, _ in final)),
        wrong=[dict(photo=p, labeled=l['component'], clip=s.get('component') or None,
                    ai=(s.get('vision') or {}).get('component')) for p, l, s in rows
               if fleetlens_part(s) and fleetlens_part(s) != l['component']])

    # Damage alerts (photo level), only where the label is assessable
    judged = [(p, l, s) for p, l, s in rows if l['condition'] != 'unassessable']
    det = [(bool(s.get('boxes')), l['condition'] == 'visible_defect') for _, l, s in judged]
    ai = [(bool((s.get('vision') or {}).get('visible_defects')), l['condition'] == 'visible_defect') for _, l, s in judged]
    out['alerts'] = dict(
        detectors_all_photos=confusion(det), ai_notes_all_photos=confusion(ai),
        by_part={part: confusion([(bool(s.get('boxes')), l['condition'] == 'visible_defect')
                                  for _, l, s in judged if l['component'] == part]) for part in sorted(DETECTOR_PARTS)},
        missed_defects=[dict(photo=p, part=l['component'], types=[d['type'] for d in l['defects']])
                        for p, l, s in judged if l['condition'] == 'visible_defect' and not s.get('boxes')],
        false_alerts=[dict(photo=p, part=l['component'], boxes=len(s['boxes']))
                      for p, l, s in judged if l['condition'] == 'no_visible_issue' and s.get('boxes')])

    # Localisation of individual labeled defects
    defects = [(d, s.get('boxes') or []) for _, l, s in rows for d in l['defects']]
    by_type = {}
    for d, boxes in defects:
        t = by_type.setdefault(d['type'], [0, 0])
        t[1] += 1
        t[0] += covered(d['box'], boxes)
    out['boxes'] = dict(labeled_defects=len(defects), covered=sum(covered(d['box'], b) for d, b in defects),
                        by_type={k: dict(covered=v[0], total=v[1]) for k, v in sorted(by_type.items())})

    # Photo quality
    flagged = [(bool((s.get('quality') or {}).get('flags')) or s.get('state') == 'retake', l['quality'] != 'good')
               for _, l, s in rows]
    out['quality'] = confusion(flagged)
    return out


def pct(v):
    return '–' if v is None else f'{v * 100:.0f}%'


def markdown(r):
    a, p, b, q = r['alerts'], r['parts'], r['boxes'], r['quality']
    lines = [f"# FleetLens vs. reviewer labels\n", f"{r['scored']} labeled photos scored "
             f"({r['labeled']} labeled; {len(r['missing_suggestions'])} without model suggestions).\n",
             "## Part recognition\n", "| | Photos | Accuracy |", "|---|---:|---:|",
             f"| CLIP router (when it routed) | {p['clip_routed']} | {pct(p['clip_accuracy_when_routed'])} |",
             f"| CLIP abstained | {p['clip_abstained']} | |",
             f"| FleetLens final part (CLIP, else AI) | {p['fleetlens_labeled']} | {pct(p['fleetlens_accuracy_when_labeled'])} |",
             f"| Qwen AI inspector alone | | {pct(p['vision_accuracy'])} |\n",
             "## Damage alerts (photo level, \"Can't tell\" excluded)\n",
             "| Source | Photos | Found | Missed | False alerts | Recall | Precision | False-alert rate |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for name, c in [('Detectors, all photos', a['detectors_all_photos']), ('Qwen notes, all photos', a['ai_notes_all_photos'])] + \
            [(f'Detectors, {k}', v) for k, v in a['by_part'].items()]:
        lines.append(f"| {name} | {c['photos']} | {c['true_alerts']} | {c['missed']} | {c['false_alerts']} | "
                     f"{pct(c['recall'])} | {pct(c['precision'])} | {pct(c['false_alert_rate'])} |")
    lines += ["", "## Defect boxes covered by a detector box\n",
              f"{b['covered']} of {b['labeled_defects']} labeled defects.\n", "| Defect type | Covered |", "|---|---:|"]
    lines += [f"| {k} | {v['covered']}/{v['total']} |" for k, v in b['by_type'].items()]
    lines += ["", "## Photo quality hints\n",
              f"Retake hints caught {q['true_alerts']} of {q['true_alerts'] + q['missed']} poor photos "
              f"and flagged {q['false_alerts']} good ones.\n", "## Photos to look at\n",
              "Missed defects: " + (', '.join(f"{m['photo']} ({', '.join(m['types'])})" for m in a['missed_defects']) or 'none'),
              "", "False alerts: " + (', '.join(f"{m['photo']} ({m['part']})" for m in a['false_alerts']) or 'none'),
              "", "Wrong part: " + (', '.join(f"{m['photo']} (labeled {m['labeled']}, CLIP {m['clip']}, AI {m['ai']})"
                                              for m in p['wrong']) or 'none'),
              "", "_Labels are reviewer judgements from photos; metrics are only as good as the labels._"]
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', type=Path, default=ROOT / 'data/pti_nov23')
    parser.add_argument('--suggestions', default='model_suggestions.json',
                        help='Model suggestions file inside --data (e.g. a replay after a settings change).')
    parser.add_argument('--out', default=None, help='Report file stem (default depends on --with-drafts).')
    parser.add_argument('--with-drafts', action='store_true',
                        help='Fill unlabeled photos with Claude draft labels (provisional report).')
    args = parser.parse_args()
    labels = load_labels(args.data / 'pti_labels_v1.sqlite3')
    confirmed = len(labels)
    if args.with_drafts:
        drafts = json.loads((args.data / 'draft_labels_claude.json').read_text())['labels']
        labels = {**drafts, **labels}
    suggestions = json.loads((args.data / args.suggestions).read_text())
    if not labels:
        raise SystemExit('No labels yet: label some photos in the label desk first.')
    result = evaluate(labels, suggestions)
    result['confirmed_labels'] = confirmed
    stem = args.out or ('evaluation_provisional' if args.with_drafts else 'evaluation_v1')
    (args.data / f'{stem}.json').write_text(json.dumps(result, indent=1))
    report = markdown(result)
    if args.with_drafts:
        report = (f"> **Provisional.** {confirmed} reviewer-confirmed labels; the other "
                  f"{len(labels) - confirmed} photos use Claude's draft labels, made from the photos and not "
                  "technician-confirmed.\n\n") + report
    (args.data / f'{stem}.md').write_text(report)
    print(report)


if __name__ == '__main__':
    main()
