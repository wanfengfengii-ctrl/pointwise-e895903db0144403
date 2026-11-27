from dataclasses import asdict, dataclass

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
    replaces_receipt_id: str | None = None

    def to_wire(self):
        wire = asdict(self)
        if self.replaces_receipt_id is None:
            wire.pop('replaces_receipt_id')
        return wire


@dataclass(frozen=True)
class FrozenActuals:
    result_id: str
    receipts: tuple[ActualReceipt, ...]
    missing_places: tuple[int, ...]


class ActualsUnavailable(Exception):
    pass


def _decode_receipt(raw):
    identities = ('receipt_id', 'request_id', 'result_id', 'heat_id', 'runner', 'event_id')
    require_fields(raw, (*identities, 'place', 'finish_ms', 'elapsed_ms', 'photo_id'),
                   ('replaces_receipt_id',))
    for field in identities:
        identifier(raw[field], field)
    integer(raw['place'], 'place', minimum=1)
    integer(raw['finish_ms'], 'finish_ms')
    integer(raw['elapsed_ms'], 'elapsed_ms', minimum=0)
    optional_identifier(raw['photo_id'], 'photo_id')
    optional_identifier(raw.get('replaces_receipt_id'), 'replaces_receipt_id')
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

    def finalize(self, result_id, places):
        request = {'result_id': result_id, 'places': list(places)}
        try:
            status, payload = post_json(self.peer_url, '/finalize', request)
            if status != 200:
                raise ActualsUnavailable(f'Finalize endpoint returned HTTP {status}')
            require_fields(payload, ('result_id', 'receipts', 'missing_places'))
            if payload['result_id'] != result_id or not isinstance(payload['receipts'], list) \
                    or not isinstance(payload['missing_places'], list):
                raise ActualsUnavailable('Unverifiable finalize response')
            receipts = tuple(_decode_receipt(raw) for raw in payload['receipts'])
            missing = tuple(integer(place, 'place', minimum=1) for place in payload['missing_places'])
            return FrozenActuals(result_id, receipts, missing)
        except (PeerUnavailable, BusinessError) as exc:
            raise ActualsUnavailable('Could not finalise actual receipts') from exc
