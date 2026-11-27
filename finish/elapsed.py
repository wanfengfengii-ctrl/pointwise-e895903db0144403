from dataclasses import dataclass
from itertools import groupby

from finish.events import FinishEvent
from local_http import BusinessError, integer


@dataclass(frozen=True)
class ElapsedGroup:
    elapsed_ms: int
    place: int
    events: tuple[FinishEvent, ...]


def calculate_elapsed_ms(start_ms, finish_ms):
    integer(start_ms, 'start_ms')
    integer(finish_ms, 'finish_ms')
    if finish_ms < start_ms:
        raise BusinessError(409, 'finish_before_start')
    return finish_ms - start_ms


def group_by_elapsed(events, runners):
    roster_index = {runner: position for position, runner in enumerate(runners)}
    sorted_events = sorted(events, key=lambda event: (event.elapsed_ms, roster_index[event.runner]))
    groups = []
    place = 1
    for elapsed_ms, members in groupby(sorted_events, key=lambda event: event.elapsed_ms):
        tied_events = tuple(members)
        groups.append(ElapsedGroup(elapsed_ms, place, tied_events))
        place += len(tied_events)
    return tuple(groups)
