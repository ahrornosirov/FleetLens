"""Rehearse a staged checklist inspection in a temporary, separate instance."""
import argparse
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

    case = call('POST','/api/inspections',json=dict(truck_id='DEMO · staged photo set', inspection_date='2026-12-02',checklist_profile=PROFILE))
    url = '/api/inspections/'+case['id']
    for name in ('pti_104.png','pti_063.png'):
        with (IMAGES/name).open('rb') as photo:
            uploaded=call('POST',url+'/photos',data={'photos':(photo,name)})
        record=next(p for p in uploaded['inspection']['photos'] if p['original_name']==name)
        endpoint='/api/photos/'+record['id']
        call('POST',endpoint+'/tire-check')
        call('PATCH',endpoint,json=dict(component='tires_wheels', finding='unreviewed',
                                        notes='Demonstration photo. Wheel position has not been verified.'))
    call('PUT',url+'/requests/left_front_tire',json={'instruction':'Please send a clear close-up of the left-front tire.'})
    exported=call('GET',url+'/export')
    requested=next(v for v in exported['view_checklist']['items'] if v['key']=='left_front_tire')
    assert requested['request_status']=='open' and exported['tire_alerts']
    print(f"Verified {len(exported['photos'])} photos, {len(exported['tire_alerts'])} alerted photo(s), "
          "an open left-front request and the JSON export.")
    return exported


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify the workflow and exit.')
    parser.add_argument('--port', type=int, default=5061)
    args=parser.parse_args()
    with TemporaryDirectory() as tmp:
        demo=create_app({'DATA_DIR':tmp})
        prepare(demo)
        if not args.check:
            demo.run(host='127.0.0.1', port=args.port)
