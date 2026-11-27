from dataclasses import dataclass

from finish.elapsed import ElapsedGroup, group_by_elapsed
from finish.events import is_capture_closed, read_finish_events, record_capture_close
from heats.state import find_heat
from local_http import BusinessError, identifier


@dataclass(frozen=True)
class ProvisionalResult:
    heat_id: str
    closed: bool
    groups: tuple[ElapsedGroup, ...]


def _require_heat(db, heat_id):
    heat = find_heat(db, identifier(heat_id, 'heat_id'))
    if heat is None:
        raise BusinessError(404, 'heat_not_found')
    return heat


def _groups(db, heat):
    return group_by_elapsed(read_finish_events(db, heat.heat_id), heat.roster.runners)


def read_provisional(db, heat_id):
    with db:
        db.execute('BEGIN')
        heat = _require_heat(db, heat_id)
        closed = is_capture_closed(db, heat_id)
        return ProvisionalResult(heat_id, closed, _groups(db, heat))


def close_capture(db, heat_id):
    with db:
        db.execute('BEGIN IMMEDIATE')
        heat = _require_heat(db, heat_id)
        if not is_capture_closed(db, heat_id):
            record_capture_close(db, heat_id)
        return ProvisionalResult(heat_id, True, _groups(db, heat))


def read_closed_groups(db, heat_id):
    heat = _require_heat(db, heat_id)
    if not is_capture_closed(db, heat_id):
        raise BusinessError(409, 'capture_open')
    return _groups(db, heat)
