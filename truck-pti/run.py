import argparse
import os
from pathlib import Path

from pti import create_app

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--paired-views', action='store_true', help='Open the experimental paired-view workspace.')
    modes.add_argument('--tire-v2', action='store_true', help='Open the retrained tire experiment on port 5061.')
    modes.add_argument('--scratch-v2', action='store_true', help='Run the four-scale scratch experiment on port 5065.')
    parser.add_argument('--resume-unassigned',action='store_true',help='Also queue untouched photos already in this workspace.')
    parser.add_argument('--vision-port', type=int, help='Enable Qwen vision review through a local Ollama server.')
    args = parser.parse_args()
    config = None
    port = 5055
    if args.paired_views or args.tire_v2 or args.scratch_v2:
        default = Path(__file__).resolve().parent / 'instance'
        workspace = 'scratch-v2' if args.scratch_v2 else 'tire-v2' if args.tire_v2 else 'paired-views'
        data = Path(os.environ.get('PTI_DATA_DIR', default)) / workspace
        config = {'DATA_DIR': data, 'PAIRED_VIEWS': True, 'TIRE_V2': args.tire_v2 or args.scratch_v2,
                  'SCRATCH_V2': args.scratch_v2}
        port = 5065 if args.scratch_v2 else 5061 if args.tire_v2 else 5058
    config = dict(config or {}, AUTO_ANALYZE=True, RESUME_UNASSIGNED=args.resume_unassigned, VISION_PORT=args.vision_port)
    create_app(config).run(host='127.0.0.1', port=port, debug=False)
