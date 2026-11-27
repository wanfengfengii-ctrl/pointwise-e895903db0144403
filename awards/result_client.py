import json
from dataclasses import dataclass

from local_http import (BusinessError, PeerUnavailable, identifier, integer, local_url,
                        optional_identifier, post_json, require_fields)


class ResultUnavailable(Exception):
    pass


def _validate_result(payload, result_id):
    require_fields(payload, ('result_id', 'heat_id', 'rows'), ('replaceable',))
    identifier(payload['heat_id'], 'heat_id')
    rows = payload['rows']
    if payload['result_id'] != result_id or not isinstance(rows, list) or not rows:
        raise ResultUnavailable('Unexpected result identity or rows')
    if 'replaceable' in payload and type(payload['replaceable']) is not bool:
        raise ResultUnavailable('Invalid replacement flag')
    runners = set()
    events = set()
    for place, row in enumerate(rows, 1):
        require_fields(row, ('place', 'runner', 'event_id', 'finish_ms', 'elapsed_ms', 'photo_id'))
        if integer(row['place'], 'place', minimum=1) != place:
            raise ResultUnavailable('Nonconsecutive places')
        runner = identifier(row['runner'], 'runner')
        event_id = identifier(row['event_id'], 'event_id')
        if runner in runners or event_id in events:
            raise ResultUnavailable('Repeated finish identity')
        runners.add(runner)
        events.add(event_id)
        integer(row['finish_ms'], 'finish_ms')
        integer(row['elapsed_ms'], 'elapsed_ms', minimum=0)
        optional_identifier(row['photo_id'], 'photo_id')
    return payload


class ResultClient:
    def __init__(self, peer_url):
        self.peer_url = local_url(peer_url)

    def fetch_result(self, result_id):
        try:
            status, payload = post_json(self.peer_url, '/result', {'result_id': result_id})
            if status == 404 and payload == {'error': 'result_not_found'}:
                return None
            if status != 200:
                raise ResultUnavailable(f'Result endpoint returned HTTP {status}')
            return _validate_result(payload, result_id)
        except (PeerUnavailable, BusinessError) as exc:
            raise ResultUnavailable('Could not verify the official result') from exc

