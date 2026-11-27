from dataclasses import dataclass

from local_http import BusinessError, identifier, integer, require_fields


@dataclass(frozen=True)
class PhotoRuling:
    elapsed_ms: int
    photo_id: str
    order: tuple[str, ...]


def validate_photo_rulings(groups, rulings):
    if not isinstance(rulings, list):
        raise BusinessError(400, 'invalid_rulings')
    tied_groups = {group.elapsed_ms: group for group in groups if len(group.events) > 1}
    by_time = {}
    for raw in rulings:
        require_fields(raw, ('elapsed_ms', 'photo_id', 'order'))
        elapsed_ms = integer(raw['elapsed_ms'], 'elapsed_ms', minimum=0)
        photo_id = identifier(raw['photo_id'], 'photo_id')
        if not isinstance(raw['order'], list):
            raise BusinessError(400, 'invalid_photo_order')
        order = tuple(identifier(runner, 'runner') for runner in raw['order'])
        if elapsed_ms in by_time:
            raise BusinessError(409, 'duplicate_photo_group', elapsed_ms=elapsed_ms)
        group = tied_groups.get(elapsed_ms)
        if group is None:
            raise BusinessError(409, 'unexpected_photo_group', elapsed_ms=elapsed_ms)
        members = {event.runner for event in group.events}
        if len(order) != len(members) or set(order) != members:
            raise BusinessError(409, 'photo_members_mismatch', elapsed_ms=elapsed_ms)
        by_time[elapsed_ms] = PhotoRuling(elapsed_ms, photo_id, order)
    missing = sorted(tied_groups.keys() - by_time.keys())
    if missing:
        raise BusinessError(409, 'missing_photo_groups', elapsed_ms=missing)
    return tuple(by_time[elapsed_ms] for elapsed_ms in tied_groups)
