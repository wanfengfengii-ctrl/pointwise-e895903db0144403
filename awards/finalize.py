import json

from awards.receipts import list_result_receipts
from local_http import BusinessError, identifier, integer


def _wire(receipts):
    return [receipt.to_wire() for receipt in receipts]


def _validate_places(places):
    if not isinstance(places, list) or not places:
        raise BusinessError(400, 'invalid_places')
    ordered = [integer(place, 'place', minimum=1) for place in places]
    if len(set(ordered)) != len(ordered):
        raise BusinessError(400, 'invalid_places')
    return tuple(sorted(ordered))


def finalize_actuals(db, result_id, places):
    identifier(result_id, 'result_id')
    wanted = _validate_places(places)
    with db:
        db.execute('BEGIN IMMEDIATE')
        frozen = _find_freeze(db, result_id)
        if frozen is not None:
            return frozen
        active = list_result_receipts(db, result_id)
        present = {receipt.place for receipt in active}
        missing = [place for place in wanted if place not in present]
        if missing:
            return {'result_id': result_id, 'receipts': _wire(active), 'missing_places': missing}
        payload = json.dumps([receipt.to_wire() for receipt in active])
        db.execute('INSERT INTO receipt_freezes (result_id, receipts_json) VALUES (?, ?)',
                   (result_id, payload))
        return {'result_id': result_id, 'receipts': json.loads(payload), 'missing_places': []}


def _find_freeze(db, result_id):
    row = db.execute('SELECT receipts_json FROM receipt_freezes WHERE result_id = ?',
                     (result_id,)).fetchone()
    if row is None:
        return None
    return {'result_id': result_id, 'receipts': json.loads(row['receipts_json']),
            'missing_places': []}


def is_frozen(db, result_id):
    return db.execute('SELECT 1 FROM receipt_freezes WHERE result_id = ?',
                      (result_id,)).fetchone() is not None
