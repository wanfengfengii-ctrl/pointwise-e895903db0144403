"""Reusable two-desk scenarios for the replacement verification and demo."""
import json
from concurrent.futures import ThreadPoolExecutor

from local_http import PeerUnavailable
from replacement_fixture import hold_success_reply


def open_pair(meet, heat, *, replaceable=True):
    status, opened = meet.post('timing', '/open',
                               {'heat_id': heat, 'runners': ['A', 'B'], 'start_ms': 1000})
    assert status == 200, (status, opened)
    for runner in ('A', 'B'):
        status, event = meet.post('timing', '/punch', {
            'heat_id': heat, 'runner': runner,
            'event_id': f'{heat}-{runner}', 'finish_ms': 2400,
        })
        assert status == 200, (status, event)
    status, closed = meet.post('timing', '/provisional', {'heat_id': heat, 'close': True})
    assert status == 200, (status, closed)
    status, result = meet.post('timing', '/publish', {
        'heat_id': heat, 'replaceable': replaceable,
        'rulings': [{'elapsed_ms': 1400, 'photo_id': 'P01', 'order': ['A', 'B']}],
    })
    assert status == 200, (status, result)
    return result


def issue(meet, result, request_id, place):
    status, receipt = meet.post('awards', '/issue', {
        'request_id': request_id, 'result_id': result['result_id'],
        'place': place, 'runner': 'A' if place == 1 else 'B',
    })
    assert status == 200, (status, receipt)
    return receipt


def replace(meet, request_id, original_request_id):
    return meet.post('awards', '/replace', {
        'request_id': request_id, 'original_request_id': original_request_id,
    })


def seal(meet, result):
    return meet.post('timing', '/seal',
                     {'heat_id': result['heat_id'], 'result_id': result['result_id']})


def lookup(meet, request_id):
    return meet.post('awards', '/receipt', {'request_id': request_id})


def read_report(meet, heat):
    return meet.post('timing', '/report', {'heat_id': heat})


def actuals(meet, result):
    status, payload = meet.post('awards', '/actuals', {'result_id': result['result_id']})
    assert status == 200, (status, payload)
    return payload['receipts']


def replace_then_seal(meet, heat='R'):
    """Official result -> a0 -> short seal -> a1 -> b0 -> sealed with the new receipt."""
    result = open_pair(meet, heat)
    a0 = issue(meet, result, 'a0', 1)
    short_seal = seal(meet, result)
    a1 = replace(meet, 'a1', 'a0')
    b0 = issue(meet, result, 'b0', 2)
    report = seal(meet, result)
    return {
        'result': result,
        'issued': {'a0': a0, 'a1': a1, 'b0': b0},
        'short_seal': short_seal,
        'report': report,
        'lookup_original': lookup(meet, 'a0'),
        'lookup_replacement': lookup(meet, 'a1'),
        'actuals': actuals(meet, result),
    }


def seal_then_reject(meet, heat='S'):
    """All originals issued and sealed, then a replacement is refused."""
    result = open_pair(meet, heat)
    a0 = issue(meet, result, 's-a0', 1)
    b0 = issue(meet, result, 's-b0', 2)
    report = seal(meet, result)
    refused = replace(meet, 's-a1', 's-a0')
    return {'result': result, 'issued': {'a0': a0, 'b0': b0}, 'report': report,
            'refused': refused, 'after_actuals': actuals(meet, result),
            'after_report': read_report(meet, heat),
            'lookup_replacement': lookup(meet, 's-a1')}


def lost_replace_reply(meet, heat='T'):
    """The replacement commits but its 200 is lost; retry replays the same receipt."""
    result = open_pair(meet, heat)
    issue(meet, result, 't-a0', 1)
    issue(meet, result, 't-b0', 2)
    meet.drop_next_success('awards', '/replace')
    try:
        replace(meet, 't-a1', 't-a0')
    except PeerUnavailable:
        lost = 'reply_lost'
    else:
        lost = 'reply_delivered'
    first = replace(meet, 't-a1', 't-a0')
    meet.reopen('awards')
    again = replace(meet, 't-a1', 't-a0')
    sealed = seal(meet, result)
    return {'result': result, 'lost': lost, 'first': first, 'again': again,
            'sealed': sealed, 'lookup_original': lookup(meet, 't-a0'),
            'actuals': actuals(meet, result)}


def offline_replace(meet, heat='U'):
    """A replacement that cannot verify the result reports pending and can be retried."""
    result = open_pair(meet, heat)
    issue(meet, result, 'u-a0', 1)
    issue(meet, result, 'u-b0', 2)
    meet.stop('timing')
    pending = replace(meet, 'u-a1', 'u-a0')
    missing = lookup(meet, 'u-a1')
    meet.start('timing')
    resumed = replace(meet, 'u-a1', 'u-a0')
    sealed = seal(meet, result)
    return {'result': result, 'pending': pending, 'missing': missing,
            'resumed': resumed, 'sealed': sealed}


def overlap_replace_first(meet, heat='V'):
    """The replacement commits before a concurrent seal decides; the new receipt is frozen."""
    result = open_pair(meet, heat)
    issue(meet, result, 'v-a0', 1)
    issue(meet, result, 'v-b0', 2)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with hold_success_reply(meet, 'awards', '/replace') as reached:
            pending = pool.submit(replace, meet, 'v-a1', 'v-a0')
            assert reached.wait(2) and not pending.done(), 'replacement was not held'
            sealed = seal(meet, result)
        replacement = pending.result(timeout=6)
    return {'result': result, 'replacement': replacement, 'sealed': sealed,
            'actuals': actuals(meet, result)}


def overlap_seal_first(meet, heat='W'):
    """The seal freezes the final receipts before a concurrent replacement decides."""
    result = open_pair(meet, heat)
    issue(meet, result, 'w-a0', 1)
    issue(meet, result, 'w-b0', 2)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with hold_success_reply(meet, 'awards', '/finalize') as reached:
            pending = pool.submit(seal, meet, result)
            assert reached.wait(2) and not pending.done(), 'seal was not held'
            refused = replace(meet, 'w-a1', 'w-a0')
        sealed = pending.result(timeout=6)
    return {'result': result, 'refused': refused, 'sealed': sealed,
            'lookup_replacement': lookup(meet, 'w-a1')}


def dumps(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2)
