from dataclasses import dataclass

from local_http import BusinessError


@dataclass(frozen=True)
class VerifiedPlace:
    result_id: str
    heat_id: str
    place: int
    runner: str
    event_id: str
    finish_ms: int
    elapsed_ms: int
    photo_id: str | None


def verify_place(client, result_id, place, runner):
    result = client.fetch_result(result_id)
    if result is None:
        raise BusinessError(404, 'result_not_found')
    if place > len(result['rows']):
        raise BusinessError(409, 'place_not_in_result')
    row = result['rows'][place - 1]
    if row['runner'] != runner:
        raise BusinessError(409, 'runner_not_at_place')
    return VerifiedPlace(result_id=result_id, heat_id=result['heat_id'], **row)
