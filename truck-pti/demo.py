"""Rehearse a staged checklist inspection in a temporary, separate instance."""
import argparse
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from pti import create_app
from pti.checklist import PROFILE

IMAGES = Path(__file__).resolve().parent.parent / 'training/data/pti_nov23/images'


def prepare(app):
    client = app.test_client()
    csrf = re.search(r'name="csrf-token" content="([^"]+)"',client.get('/').text)[1]
    headers = {'X-CSRF-Token':csrf}

    def call(method, url, **kwargs):
        response = client.open(url, method=method, headers=headers, **kwargs)
        if not 200 <= response.status_code < 300:
            raise RuntimeError(f'{url} returned {response.status_code}: {response.text}')
        return response.json

    case = call('POST','/api/inspections',json=dict(truck_id='DEMO · staged photo set', inspection_date='2026-12-14',checklist_profile=PROFILE))
    url = '/api/inspections/'+case['id']
    examples = (
        ('pti_104.png', 'tires_wheels', '', 'unreviewed', 'tire', 'Wheel position has not been verified.'),
        ('pti_101.png', 'body_panels', '', 'unreviewed', 'body', 'Review the highlighted area against the original.'),
        ('pti_133.png', 'mirrors_glass', 'windshield', 'unassessable', None, 'Reflections obscure part of the glass.'),
    )
    for name, component, view, finding, model, notes in examples:
        with (IMAGES/name).open('rb') as photo:
            uploaded = call('POST', url+'/photos', data={'photos': (photo, name)})
        record = next(p for p in uploaded['inspection']['photos'] if p['original_name'] == name)
        endpoint = '/api/photos/'+record['id']
        call('PATCH', endpoint, json=dict(component=component, view_key=view, finding=finding, notes=notes))
        if model:
            call('POST', endpoint+f'/{model}-check')
    call('PUT', url+'/requests/windshield',
         json={'instruction':'Retake the windshield from an angle with fewer reflections.'})
    exported = call('GET', url+'/export')
    maintenance = exported['maintenance_report']
    assert any(task['view_key']=='windshield' and task['kind']=='view_request' for task in maintenance['follow_ups'])
    if app.config['PAIRED_VIEWS']:
        assert all(any(p[model] and p[model]['inference_method'] == 'paired_views_v1'
                       for p in exported['photos']) for model in ('tire_check', 'body_check'))
    else:
        assert {cue['source'] for row in maintenance['evidence'] for cue in row['model_cues']} == {'tire', 'body'}
    reopened = create_app({'TESTING':True, 'DATA_DIR':app.config['DATA_DIR']}).test_client()
    assert reopened.get(url+'/export').json['maintenance_report'] == maintenance
    print('Verified three real photos, tire and body checks, a windshield retake and the reopened JSON report.')
    return exported


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify the workflow and exit.')
    parser.add_argument('--paired-views', action='store_true', help='Run the experimental models on paired views.')
    parser.add_argument('--export-report', type=Path, help='Save the staged inspection JSON to a new file.')
    parser.add_argument('--port', type=int, default=5056)
    args=parser.parse_args()
    with TemporaryDirectory() as tmp:
        demo=create_app({'DATA_DIR':tmp, 'PAIRED_VIEWS':args.paired_views})
        report = prepare(demo)
        if args.export_report:
            with args.export_report.open('x', encoding='utf-8') as output:
                json.dump(report, output, indent=2, ensure_ascii=False)
                output.write('\n')
        if not args.check:
            demo.run(host='127.0.0.1', port=args.port)
