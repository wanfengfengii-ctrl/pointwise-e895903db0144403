from dataclasses import asdict

from awards.eligibility import verify_place
from awards.receipts import (AwardReceipt, find_receipt_by_place, find_receipt_info,
                             insert_receipt)
from awards.result_client import ResultUnavailable
from local_http import BusinessError, identifier, integer


def _replay(db, request_id, result_id, place, runner):
    info = find_receipt_info(db, request_id)
    if info is None:
        return None
    if info['operation'] != 'issue':
        raise BusinessError(409, 'request_conflict')
    receipt = info['receipt']
    if (receipt.result_id, receipt.place, receipt.runner) != (result_id, place, runner):
        raise BusinessError(409, 'request_conflict')
    return receipt


def issue_receipt(db, request_id, result_id, place, runner, *, result_client):
    identifier(request_id, 'request_id')
    identifier(result_id, 'result_id')
    identifier(runner, 'runner')
    integer(place, 'place', minimum=1)
    saved = _replay(db, request_id, result_id, place, runner)
    if saved is not None:
        return saved
    try:
        verified = verify_place(result_client, result_id, place, runner)
    except ResultUnavailable as exc:
        raise BusinessError(503, 'result_pending') from exc

    with db:
        db.execute('BEGIN IMMEDIATE')
        saved = _replay(db, request_id, result_id, place, runner)
        if saved is not None:
            return saved
        if find_receipt_by_place(db, result_id, place) is not None:
            raise BusinessError(409, 'place_already_issued')
        receipt = AwardReceipt(receipt_id=f'receipt-{request_id}', request_id=request_id,
                               **asdict(verified))
        insert_receipt(db, receipt)
        return receipt
