"""Assertive checks for the misprinted-receipt replacement handover."""
import sys

from replacement_scenarios import (lost_replace_reply, offline_replace,
                                   open_pair, overlap_replace_first, overlap_seal_first,
                                   replace, replace_then_seal, seal_then_reject)
from tests.http_fixture import LocalMeet


def _expect(condition, message):
    if not condition:
        raise AssertionError(message)


def check_replace_then_seal(meet):
    outcome = replace_then_seal(meet)
    _expect(outcome['short_seal'] == (409, {'error': 'missing_awards', 'missing_places': [2]}),
            f"short seal did not report only place 2: {outcome['short_seal']}")
    original = outcome['issued']['a0']
    replace_status, replacement = outcome['issued']['a1']
    _expect(replace_status == 200, f'replacement failed: {replace_status} {replacement}')
    _expect(replacement['replaces_receipt_id'] == original['receipt_id'],
            'replacement does not reference the original receipt')
    _expect(replacement['receipt_id'] != original['receipt_id'], 'replacement reused the receipt id')
    for field in ('result_id', 'heat_id', 'place', 'runner', 'event_id', 'finish_ms',
                  'elapsed_ms', 'photo_id'):
        _expect(replacement[field] == original[field], f'replacement changed {field}')
    _expect(outcome['lookup_original'] == (200, original), 'original request no longer reads the original')
    _expect(outcome['lookup_replacement'] == (200, replacement),
            'replacement request does not read the replacement')
    active = outcome['actuals']
    _expect([item['request_id'] for item in active] == ['a1', 'b0'],
            f'active receipts are wrong: {[item["request_id"] for item in active]}')
    report_status, report = outcome['report']
    _expect(report_status == 200, f'seal failed: {report_status} {report}')
    _expect([item['request_id'] for item in report['receipts']] == ['a1', 'b0'],
            'the sealed handover did not freeze the replacement')
    _expect(report['receipts'][0]['replaces_receipt_id'] == original['receipt_id'],
            'the sealed replacement lost its original reference')
    meet.stop('awards')
    meet.reopen('timing')
    reread = meet.post('timing', '/report', {'heat_id': 'R'})
    _expect(reread == (200, report), 'frozen report changed after reopening the timing desk')
    seal_replay = meet.post('timing', '/seal', {'heat_id': 'R', 'result_id': report['result_id']})
    _expect(seal_replay == (200, report), 'sealed handover did not replay from the timing desk')


def check_seal_then_reject(meet):
    outcome = seal_then_reject(meet)
    _expect(outcome['report'][0] == 200, f'seal failed: {outcome["report"]}')
    _expect(outcome['refused'][0] == 409 and outcome['refused'][1]['error'] == 'seal_decided',
            f'late replacement was not refused: {outcome["refused"]}')
    _expect(outcome['lookup_replacement'] == (404, {'error': 'receipt_not_found'}),
            'a refused replacement left a receipt behind')
    before = [item['request_id'] for item in outcome['report'][1]['receipts']]
    after = [item['request_id'] for item in outcome['after_actuals']]
    _expect(after == before == ['s-a0', 's-b0'], f'final receipts changed: {after}')
    _expect(outcome['after_report'] == outcome['report'], 'report changed after a refused replacement')


def check_lost_reply(meet):
    outcome = lost_replace_reply(meet)
    _expect(outcome['lost'] == 'reply_lost', 'the successful reply was not lost')
    _expect(outcome['again'] == outcome['first'], 'retry did not replay the first replacement')
    _expect(outcome['sealed'][0] == 200, f'seal failed: {outcome["sealed"]}')
    sealed = outcome['sealed'][1]['receipts']
    _expect([item['request_id'] for item in sealed] == ['t-a1', 't-b0'],
            'the sealed handover did not keep the recovered replacement')
    _expect(outcome['actuals'] == sealed, 'active receipts differ from the sealed handover')
    _expect(outcome['lookup_original'][1]['request_id'] == 't-a0',
            'the original request no longer reads its own receipt')
    meet.stop('timing')
    _expect(replace(meet, 't-a1', 't-a0') == (200, outcome['again'][1]),
            'a completed replacement was not replayed from the local desk')
    _expect(meet.post('awards', '/receipt', {'request_id': 't-a0'})
            == (200, outcome['lookup_original'][1]),
            'the local original receipt was unreadable while the timing desk was down')


def check_offline_retry(meet):
    outcome = offline_replace(meet)
    _expect(outcome['pending'] == (503, {'error': 'result_pending'}),
            f'offline replacement did not report pending: {outcome["pending"]}')
    _expect(outcome['missing'] == (404, {'error': 'receipt_not_found'}),
            'a pending replacement left a receipt behind')
    _expect(outcome['resumed'][0] == 200 and outcome['resumed'][1]['request_id'] == 'u-a1',
            'the returned replacement did not complete')
    _expect([item['request_id'] for item in outcome['sealed'][1]['receipts']] == ['u-a1', 'u-b0'],
            'the completed replacement was not sealed')


def check_publish_flags(meet):
    result = open_pair(meet, 'F')
    _expect(result.get('replaceable') is True, 'replaceable result is missing the flag')
    stored = meet.post('timing', '/result', {'result_id': result['result_id']})
    _expect(stored == (200, result), 'result lookup dropped the replacement flag')
    plain = meet.post('timing', '/open',
                      {'heat_id': 'G', 'runners': ['A'], 'start_ms': 1000})
    _expect(plain[0] == 200, plain)
    for kind, request in (('punch', {'heat_id': 'G', 'runner': 'A', 'event_id': 'G-A', 'finish_ms': 1000}),
                          ('close', {'heat_id': 'G', 'close': True}),
                          ('publish', {'heat_id': 'G'})):
        path = {'punch': '/punch', 'close': '/provisional', 'publish': '/publish'}[kind]
        status, body = meet.post('timing', path, request)
        _expect(status == 200, (path, body))
        if kind == 'publish':
            _expect('replaceable' not in body, 'a plain result gained the replacement flag')


def check_overlaps(meet):
    won = overlap_replace_first(meet)
    status, replacement = won['replacement']
    _expect(status == 200, f'overlapping replacement failed: {status} {replacement}')
    _expect([item['receipt_id'] for item in won['sealed'][1]['receipts']]
            == [replacement['receipt_id'], 'receipt-v-b0'],
            'the seal ignored a replacement that had already taken effect')
    _expect(won['actuals'] == won['sealed'][1]['receipts'], 'active receipts differ after overlap')

    lost = overlap_seal_first(meet)
    _expect(lost['refused'] == (409, {'error': 'seal_decided'}),
            f'the replacement was not refused after the seal: {lost["refused"]}')
    _expect([item['receipt_id'] for item in lost['sealed'][1]['receipts']]
            == ['receipt-w-a0', 'receipt-w-b0'], 'the sealed handover lost its originals')
    _expect(lost['lookup_replacement'] == (404, {'error': 'receipt_not_found'}),
            'a refused overlapping replacement left a receipt behind')


CHECKS = (
    ('publish flags', check_publish_flags),
    ('replace then seal', check_replace_then_seal),
    ('seal then reject', check_seal_then_reject),
    ('lost reply', check_lost_reply),
    ('offline retry', check_offline_retry),
    ('overlapping decisions', check_overlaps),
)


def main():
    for label, check in CHECKS:
        with LocalMeet() as meet:
            check(meet)
        print(f'REPLACEMENT CHECK OK {label}')
    print('REPLACEMENT CHECK PASS replace-then-seal, seal-then-reject, lost-reply, '
          'offline-retry, overlap')
    return 0


if __name__ == '__main__':
    sys.exit(main())
