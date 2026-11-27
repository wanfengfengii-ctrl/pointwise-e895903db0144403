from finish.elapsed import calculate_elapsed_ms
from finish.events import (FinishEvent, find_finish_event, find_runner_finish,
                           insert_finish_event, is_capture_closed)
from heats.state import find_heat
from local_http import BusinessError, identifier, integer


def record_punch(db, heat_id, runner, event_id, finish_ms):
    identifier(heat_id, 'heat_id')
    identifier(runner, 'runner')
    identifier(event_id, 'event_id')
    integer(finish_ms, 'finish_ms')
    with db:
        db.execute('BEGIN IMMEDIATE')
        saved = find_finish_event(db, event_id)
        if saved is not None:
            if (saved.heat_id, saved.runner, saved.finish_ms) != (heat_id, runner, finish_ms):
                raise BusinessError(409, 'event_conflict')
            return saved
        heat = find_heat(db, heat_id)
        if heat is None:
            raise BusinessError(404, 'heat_not_found')
        if not heat.roster.contains(runner):
            raise BusinessError(409, 'runner_not_registered')
        if is_capture_closed(db, heat_id):
            raise BusinessError(409, 'capture_closed')
        if find_runner_finish(db, heat_id, runner) is not None:
            raise BusinessError(409, 'runner_already_finished')
        elapsed_ms = calculate_elapsed_ms(heat.start_ms, finish_ms)
        event = FinishEvent(event_id, heat_id, runner, finish_ms, elapsed_ms)
        insert_finish_event(db, event)
        return event
