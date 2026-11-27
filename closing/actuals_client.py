from dataclasses import dataclass

from local_http import (BusinessError, PeerUnavailable, identifier, integer, local_url,
                        optional_identifier, post_json, require_fields)


@dataclass(frozen=True)
class ActualReceipt:
    receipt_id: str
    request_id: str
    result_id: str
    heat_id: str
    place: int
    runner: str
    event_id: str
    finish_ms: int
    elapsed_ms: int
    photo_id: str | None


class ActualsUnavailable(Exception):
    pass


def _decode_receipt(raw):
    identities = ('receipt_id', 'request_id', 'result_id', 'heat_id', 'runner', 'event_id')
    require_fields(raw, (*identities, 'place', 'finish_ms', 'elapsed_ms', 'photo_id'))
    for field in identities:
        identifier(raw[field], field)
    integer(raw['place'], 'place', minimum=1)
    integer(raw['finish_ms'], 'finish_ms')
    integer(raw['elapsed_ms'], 'elapsed_ms', minimum=0)
    optional_identifier(raw['photo_id'], 'photo_id')
    return ActualReceipt(**raw)


class ActualsClient:
    def __init__(self, peer_url):
        self.peer_url = local_url(peer_url)

    def fetch_actuals(self, result_id):
        try:
            status, payload = post_json(self.peer_url, '/actuals', {'result_id': result_id})
            if status != 200:
                raise ActualsUnavailable(f'Actuals endpoint returned HTTP {status}')
            require_fields(payload, ('result_id', 'receipts'))
            if payload['result_id'] != result_id or not isinstance(payload['receipts'], list):
                raise ActualsUnavailable('Unverifiable actuals response')
            return tuple(_decode_receipt(raw) for raw in payload['receipts'])
        except (PeerUnavailable, BusinessError) as exc:
            raise ActualsUnavailable('Could not verify actual receipts') from exc
