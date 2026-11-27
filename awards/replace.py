from dataclasses import replace as dataclass_replace

from awards.finalize import is_frozen
from awards.receipts import (find_receipt_info, has_replacement, insert_receipt,
                             supersede_receipt)
from awards.result_client import ResultUnavailable
from local_http import BusinessError, identifier


def _replay(info, original_request_id):
    if info['operation'] != 'replace' or info['original_request_id'] != original_request_id:
        raise BusinessError(409, 'request_conflict')
    return info['receipt']


def _require_original(db, original_request_id):
    info = find_receipt_info(db, original_request_id)
    if info is None:
        raise BusinessError(404, 'receipt_not_found')
    if info['operation'] != 'issue' or info['receipt'].replaces_receipt_id is not None:
        raise BusinessError(409, 'original_not_replaceable')
    return info['receipt']


def _require_open_place(db, receipt):
    if is_frozen(db, receipt.result_id):
        raise BusinessError(409, 'seal_decided')
    if has_replacement(db, receipt.result_id, receipt.place):
        raise BusinessError(409, 'place_already_replaced')


def replace_receipt(db, request_id, original_request_id, *, result_client):
    identifier(request_id, 'request_id')
    identifier(original_request_id, 'original_request_id')
    info = find_receipt_info(db, request_id)
    if info is not None:
        return _replay(info, original_request_id)
    original = _require_original(db, original_request_id)
    try:
        result = result_client.fetch_result(original.result_id)
    except ResultUnavailable as exc:
        raise BusinessError(503, 'result_pending') from exc
    if result is None:
        raise BusinessError(404, 'result_not_found')
    if not result.get('replaceable'):
        raise BusinessError(409, 'replacement_not_enabled')

    with db:
        db.execute('BEGIN IMMEDIATE')
        info = find_receipt_info(db, request_id)
        if info is not None:
            return _replay(info, original_request_id)
        current = _require_original(db, original_request_id)
        _require_open_place(db, current)
        receipt = dataclass_replace(current, receipt_id=f'receipt-{request_id}',
                                    request_id=request_id,
                                    replaces_receipt_id=current.receipt_id)
        supersede_receipt(db, current.receipt_id)
        insert_receipt(db, receipt, operation='replace', original_request_id=original_request_id)
        return receipt
