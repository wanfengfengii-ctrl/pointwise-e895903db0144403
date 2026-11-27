from heats.registration import match_registration, prepare_registration
from heats.state import HeatRecord, find_heat, insert_open_heat
from local_http import BusinessError, integer


def open_heat(db, heat_id, runners, start_ms):
    registration = prepare_registration(heat_id, runners)
    start_ms = integer(start_ms, 'start_ms')
    with db:
        db.execute('BEGIN IMMEDIATE')
        existing = find_heat(db, registration.heat_id)
        if existing is not None:
            match_registration(existing, registration)
            if existing.start_ms != start_ms:
                raise BusinessError(409, 'heat_conflict')
            return existing
        record = HeatRecord(registration.heat_id, registration.roster, start_ms)
        insert_open_heat(db, record)
        return record
