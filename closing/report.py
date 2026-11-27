from dataclasses import dataclass

from closing.actuals_client import ActualReceipt
from closing.reconcile import Reconciliation
from judging.results import OfficialResult


@dataclass(frozen=True)
class ClosingReport:
    heat_id: str
    result_id: str
    result: OfficialResult
    receipts: tuple[ActualReceipt, ...]

    def to_wire(self):
        return {
            'heat_id': self.heat_id,
            'result_id': self.result_id,
            'result': self.result.to_wire(),
            'receipts': [receipt.to_wire() for receipt in self.receipts],
        }


def build_report(result: OfficialResult, reconciled: Reconciliation):
    if reconciled.missing_places:
        raise ValueError('Cannot freeze a report with missing receipts')
    return ClosingReport(result.heat_id, result.result_id, result, reconciled.receipts)
