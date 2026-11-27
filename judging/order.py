from dataclasses import dataclass

from finish.elapsed import ElapsedGroup
from judging.photos import PhotoRuling


@dataclass(frozen=True)
class OfficialRow:
    place: int
    runner: str
    event_id: str
    finish_ms: int
    elapsed_ms: int
    photo_id: str | None


def resolve_official_order(groups: tuple[ElapsedGroup, ...], rulings: tuple[PhotoRuling, ...]):
    photos = {ruling.elapsed_ms: ruling for ruling in rulings}
    rows = []
    for group in groups:
        ruling = photos.get(group.elapsed_ms)
        events = group.events
        photo_id = None
        if ruling is not None:
            by_runner = {event.runner: event for event in events}
            events = tuple(by_runner[runner] for runner in ruling.order)
            photo_id = ruling.photo_id
        for event in events:
            rows.append(OfficialRow(len(rows) + 1, event.runner, event.event_id,
                                    event.finish_ms, event.elapsed_ms, photo_id))
    return tuple(rows)
