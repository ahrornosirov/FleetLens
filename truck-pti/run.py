import argparse
import os
from pathlib import Path

from pti import create_app

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--paired-views', action='store_true', help='Open the experimental paired-view workspace.')
    modes.add_argument('--tire-v2', action='store_true', help='Open the retrained tire experiment on port 5061.')
    args = parser.parse_args()
    config = None
    port = 5055
    if args.paired_views or args.tire_v2:
        default = Path(__file__).resolve().parent / 'instance'
        data = Path(os.environ.get('PTI_DATA_DIR', default)) / ('tire-v2' if args.tire_v2 else 'paired-views')
        config = {'DATA_DIR': data, 'PAIRED_VIEWS': True, 'TIRE_V2': args.tire_v2}
        port = 5061 if args.tire_v2 else 5058
    create_app(config).run(host='127.0.0.1', port=port, debug=False)
