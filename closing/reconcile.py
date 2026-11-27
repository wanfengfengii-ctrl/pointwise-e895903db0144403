from dataclasses import dataclass

from closing.actuals_client import ActualReceipt, ActualsUnavailable
from judging.results import OfficialResult


@dataclass(frozen=True)
class Reconciliation:
    missing_places: tuple[int, ...]
    receipts: tuple[ActualReceipt, ...]


def reconcile_actuals(result: OfficialResult, actuals: tuple[ActualReceipt, ...]):
    official = {row.place: row for row in result.rows}
    verified = {}
    receipt_ids = set()
    request_ids = set()
    for receipt in actuals:
        if (receipt.result_id, receipt.heat_id) != (result.result_id, result.heat_id):
            raise ActualsUnavailable('Receipt belongs to a different result')
        row = official.get(receipt.place)
        if row is None or (receipt.runner, receipt.event_id, receipt.finish_ms, receipt.elapsed_ms, receipt.photo_id) != (
            row.runner, row.event_id, row.finish_ms, row.elapsed_ms, row.photo_id
        ):
            raise ActualsUnavailable('Receipt does not match the official place and source')
        if receipt.place in verified or receipt.receipt_id in receipt_ids or receipt.request_id in request_ids:
            raise ActualsUnavailable('Repeated receipt identity')
        receipt_ids.add(receipt.receipt_id)
        request_ids.add(receipt.request_id)
        verified[receipt.place] = receipt
    missing = tuple(place for place in official if place not in verified)
    ordered = tuple(verified[place] for place in official if place in verified)
    return Reconciliation(missing, ordered)
