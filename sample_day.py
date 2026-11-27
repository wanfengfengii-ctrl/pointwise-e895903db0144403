import argparse
import json
from pathlib import Path

from local_http import PeerUnavailable, post_json


def load_sample():
    return json.loads((Path(__file__).parent / 'samples' / 'day.json').read_text(encoding='utf-8'))


def initialize_sample(timing_url, sample):
    registration = sample['open']
    status, payload = post_json(timing_url, '/open', registration)
    if status == 200:
        return payload
    if status == 409 and payload == {'error': 'heat_conflict'}:
        return {'heat_id': registration['heat_id'], 'existing_registration_kept': True}
    raise RuntimeError(f'Sample open failed: HTTP {status}, {payload}')


def main():
    parser = argparse.ArgumentParser(description='Open the sample heat through the timing service')
    parser.add_argument('--timing', required=True)
    args = parser.parse_args()
    try:
        outcome = initialize_sample(args.timing, load_sample())
    except (OSError, ValueError, RuntimeError, PeerUnavailable) as exc:
        parser.exit(1, f'{exc}\n')
    print(json.dumps(outcome, ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
