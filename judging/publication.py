from finish.readout import read_closed_groups
from judging.order import resolve_official_order
from judging.photos import validate_photo_rulings
from judging.results import OfficialResult, find_result_for_heat, insert_result
from local_http import BusinessError

_UNSET = object()


def publish_result(db, heat_id, rulings=_UNSET, replaceable=False):
    if type(replaceable) is not bool:
        raise BusinessError(400, 'invalid_boolean', field='replaceable')
    with db:
        db.execute('BEGIN IMMEDIATE')
        groups = read_closed_groups(db, heat_id)
        if not groups:
            raise BusinessError(409, 'no_finishers')
        photos = validate_photo_rulings(groups, [] if rulings is _UNSET else rulings)
        rows = resolve_official_order(groups, photos)
        existing = find_result_for_heat(db, heat_id)
        if existing is not None:
            if existing.rows != rows or existing.replaceable != replaceable:
                raise BusinessError(409, 'publication_conflict')
            return existing
        result = OfficialResult(f'result-{heat_id}', heat_id, rows, replaceable)
        insert_result(db, result)
        return result
