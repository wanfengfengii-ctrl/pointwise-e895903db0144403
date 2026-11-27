"""Show the replacement receipts and closing reports produced by both decision orders."""
import sys

from replacement_scenarios import (dumps, lost_replace_reply, offline_replace,
                                   overlap_replace_first, overlap_seal_first,
                                   replace_then_seal, seal_then_reject)
from tests.http_fixture import LocalMeet


def _pick(receipt):
    keys = ('receipt_id', 'request_id', 'result_id', 'heat_id', 'place', 'runner',
            'event_id', 'finish_ms', 'elapsed_ms', 'photo_id', 'replaces_receipt_id')
    return {key: receipt[key] for key in keys if key in receipt}


def _response(response):
    status, payload = response
    if status == 200 and isinstance(payload, dict) and 'receipts' in payload:
        payload = {**payload, 'receipts': [_pick(item) for item in payload['receipts']]}
    return {'status': status, 'body': payload}


def _receipts(response):
    status, payload = response
    assert status == 200, response
    return [_pick(item) for item in payload['receipts']]


def main():
    with LocalMeet() as meet:
        replaced = replace_then_seal(meet)
        sealed_first = seal_then_reject(meet)
        lost = lost_replace_reply(meet)
        offline = offline_replace(meet)
        replace_won = overlap_replace_first(meet)
        seal_won = overlap_seal_first(meet)

    print('== replace then seal ==')
    print(dumps({
        'work_order': ['issue a0', 'seal (short)', 'replace a1 <- a0', 'issue b0', 'seal'],
        'short_seal': _response(replaced['short_seal']),
        'issued_a0': _pick(replaced['issued']['a0']),
        'issued_a1': _response(replaced['issued']['a1']),
        'issued_b0': _pick(replaced['issued']['b0']),
        'lookup_a0_is_original': _response(replaced['lookup_original']),
        'lookup_a1_is_new': _response(replaced['lookup_replacement']),
        'active_receipts': [_pick(item) for item in replaced['actuals']],
        'report': _response(replaced['report']),
    }))
    print('== seal then reject replacement ==')
    print(dumps({
        'work_order': ['issue s-a0', 'issue s-b0', 'seal', 'replace s-a1 <- s-a0'],
        'report': _response(sealed_first['report']),
        'refused_replace': _response(sealed_first['refused']),
        'report_after_refusal': _response(sealed_first['after_report']),
        'active_receipts': [_pick(item) for item in sealed_first['after_actuals']],
        'replacement_lookup': _response(sealed_first['lookup_replacement']),
    }))
    print('== recovery: lost reply and offline retry ==')
    print(dumps({
        'lost_reply': {
            'first_attempt': lost['lost'],
            'replay': _response(lost['again']),
            'sealed_receipts': _receipts(lost['sealed']),
            'active_receipts': [_pick(item) for item in lost['actuals']],
            'original_lookup': _response(lost['lookup_original']),
        },
        'offline_replace': {
            'pending': _response(offline['pending']),
            'lookup_while_pending': _response(offline['missing']),
            'resumed': _response(offline['resumed']),
            'sealed_receipts': _receipts(offline['sealed']),
        },
    }))
    print('== overlapping decisions ==')
    print(dumps({
        'replacement_decides_first': {
            'replacement': _response(replace_won['replacement']),
            'sealed_receipts': _receipts(replace_won['sealed']),
            'active_receipts': [_pick(item) for item in replace_won['actuals']],
        },
        'seal_decides_first': {
            'refused': _response(seal_won['refused']),
            'sealed_receipts': _receipts(seal_won['sealed']),
            'replacement_lookup': _response(seal_won['lookup_replacement']),
        },
    }))
    return 0


if __name__ == '__main__':
    sys.exit(main())
