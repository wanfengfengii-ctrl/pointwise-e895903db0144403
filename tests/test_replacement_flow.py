from concurrent.futures import ThreadPoolExecutor

from local_http import PeerUnavailable
from replacement_fixture import hold_success_reply
from tests.http_fixture import HTTPFlowTest


class ReplacementFlowTests(HTTPFlowTest):
    def prepare(self, heat='R', *, replaceable=True, runners=('A', 'B')):
        self.timing('/open', heat_id=heat, runners=list(runners), start_ms=1000)
        for runner in runners:
            self.timing('/punch', heat_id=heat, runner=runner,
                        event_id=f'{heat}-{runner}', finish_ms=2400)
        self.timing('/provisional', heat_id=heat, close=True)
        rulings = [{'elapsed_ms': 1400, 'photo_id': 'P01', 'order': list(runners)}]
        fields = {'heat_id': heat, 'rulings': rulings}
        if replaceable:
            fields['replaceable'] = True
        return self.timing('/publish', **fields)

    def issue(self, result, request_id, place):
        runner = result['rows'][place - 1]['runner']
        return self.awards('/issue', request_id=request_id, result_id=result['result_id'],
                           place=place, runner=runner)

    def replace(self, request_id, original_request_id, status=200):
        return self.awards('/replace', status, request_id=request_id,
                           original_request_id=original_request_id)

    def seal(self, result, status=200):
        return self.timing('/seal', status, heat_id=result['heat_id'], result_id=result['result_id'])

    def actuals(self, result):
        return self.awards('/actuals', result_id=result['result_id'])['receipts']

    def test_publish_replaceable_flag(self):
        result = self.prepare('R')
        self.assertIs(result['replaceable'], True)
        self.assertEqual(self.timing('/result', result_id=result['result_id']), result)
        self.assertEqual(result['rows'][0]['runner'], 'A')

        plain = self.prepare('S', replaceable=False)
        self.assertNotIn('replaceable', plain)
        self.assertNotIn('replaceable', self.timing('/result', result_id=plain['result_id']))

        self.meet.reopen('timing')
        replay = {'heat_id': 'R',
                  'rulings': [{'elapsed_ms': 1400, 'photo_id': 'P01', 'order': ['A', 'B']}],
                  'replaceable': True}
        self.assertEqual(self.timing('/publish', **replay), result)
        self.assertEqual(self.timing('/publish', 409, **(replay | {'replaceable': False})),
                         {'error': 'publication_conflict'})
        self.assertEqual(self.timing('/publish', 400, heat_id='R', replaceable='yes')['error'],
                         'invalid_boolean')

    def test_implicit_false_is_fixed(self):
        result = self.prepare('R', replaceable=False)
        self.assertNotIn('replaceable', result)
        self.assertEqual(self.timing('/publish', 409, **{
            'heat_id': 'R',
            'rulings': [{'elapsed_ms': 1400, 'photo_id': 'P01', 'order': ['A', 'B']}],
            'replaceable': True,
        }), {'error': 'publication_conflict'})

    def test_replace_fields_and_lookups(self):
        result = self.prepare()
        original = self.issue(result, 'a0', 1)
        replacement = self.replace('a1', 'a0')
        expected = {**original, 'request_id': 'a1', 'receipt_id': 'receipt-a1',
                    'replaces_receipt_id': original['receipt_id']}
        self.assertEqual(replacement, expected)
        self.assertEqual(replacement['result_id'], original['result_id'])
        self.assertEqual((replacement['heat_id'], replacement['place'], replacement['runner'],
                          replacement['event_id'], replacement['finish_ms'],
                          replacement['elapsed_ms'], replacement['photo_id']),
                         (original['heat_id'], original['place'], original['runner'],
                          original['event_id'], original['finish_ms'],
                          original['elapsed_ms'], original['photo_id']))
        self.assertEqual(self.awards('/receipt', request_id='a0'), original)
        self.assertEqual(self.awards('/receipt', request_id='a1'), replacement)
        self.assertEqual(self.awards('/issue', request_id='a0', result_id=result['result_id'],
                                     place=1, runner='A'), original)
        self.assertEqual(self.actuals(result), [replacement])

    def test_original_format_untouched(self):
        result = self.prepare()
        original = self.issue(result, 'a0', 1)
        self.assertNotIn('replaces_receipt_id', original)
        self.assertNotIn('replaces_receipt_id', self.actuals(result)[0])

    def test_one_replacement_per_place(self):
        result = self.prepare()
        self.issue(result, 'a0', 1)
        self.replace('a1', 'a0')
        self.replace('a2', 'a0', status=409)
        self.replace('a3', 'a1', status=409)
        self.awards('/receipt', 404, request_id='a2')
        self.awards('/receipt', 404, request_id='a3')

    def test_replace_refusals(self):
        plain = self.prepare('P', replaceable=False)
        self.issue(plain, 'p0', 1)
        self.assertEqual(self.replace('p1', 'p0', status=409),
                         {'error': 'replacement_not_enabled'})
        self.assertEqual(self.replace('x1', 'missing', status=404), {'error': 'receipt_not_found'})
        self.awards('/receipt', 404, request_id='p1')
        self.awards('/receipt', 404, request_id='x1')

    def test_shared_request_numbers(self):
        result = self.prepare()
        self.issue(result, 'a0', 1)
        self.replace('a1', 'a0')
        self.assertEqual(self.replace('a0', 'a0', status=409), {'error': 'request_conflict'})
        self.assertEqual(self.replace('a1', 'a0'), self.awards('/receipt', request_id='a1'))
        self.assertEqual(self.replace('a1', 'b0', status=409), {'error': 'request_conflict'})
        self.awards('/issue', 409, request_id='a1', result_id=result['result_id'],
                    place=2, runner='B')
        self.awards('/receipt', 404, request_id='b0')

    def test_replace_then_seal(self):
        result = self.prepare()
        original = self.issue(result, 'a0', 1)
        self.assertEqual(self.seal(result, 409),
                         {'error': 'missing_awards', 'missing_places': [2]})
        replacement = self.replace('a1', 'a0')
        second = self.issue(result, 'b0', 2)
        report = self.seal(result)
        self.assertEqual(report['receipts'], [replacement, second])
        self.assertEqual(report['receipts'][0]['replaces_receipt_id'], original['receipt_id'])
        self.assertEqual(self.actuals(result), [replacement, second])
        self.meet.stop('awards')
        self.meet.reopen('timing')
        self.assertEqual(self.timing('/report', heat_id='R'), report)
        self.assertEqual(self.seal(result), report)

    def test_seal_rejects_later_replacement(self):
        result = self.prepare('S')
        first = self.issue(result, 's-a0', 1)
        second = self.issue(result, 's-b0', 2)
        report = self.seal(result)
        self.assertEqual(report['receipts'], [first, second])
        self.assertEqual(self.replace('s-a1', 's-a0', status=409),
                         {'error': 'seal_decided'})
        self.awards('/receipt', 404, request_id='s-a1')
        self.assertEqual(self.actuals(result), [first, second])
        self.meet.stop('awards')
        self.meet.reopen('timing')
        self.assertEqual(self.timing('/report', heat_id='S'), report)

    def test_replacement_replay_after_seal(self):
        result = self.prepare()
        self.issue(result, 'a0', 1)
        self.issue(result, 'b0', 2)
        replacement = self.replace('a1', 'a0')
        report = self.seal(result)
        self.meet.reopen('awards')
        self.assertEqual(self.replace('a1', 'a0'), replacement)
        self.assertEqual(report['receipts'][0], replacement)

    def test_lost_replace_reply_replays(self):
        result = self.prepare()
        self.issue(result, 'a0', 1)
        self.issue(result, 'b0', 2)
        self.meet.drop_next_success('awards', '/replace')
        with self.assertRaises(PeerUnavailable):
            self.meet.post('awards', '/replace',
                           {'request_id': 'a1', 'original_request_id': 'a0'})
        first = self.replace('a1', 'a0')
        self.meet.reopen('awards')
        self.assertEqual(self.replace('a1', 'a0'), first)
        self.meet.stop('timing')
        self.assertEqual(self.replace('a1', 'a0'), first)
        self.assertEqual(self.awards('/receipt', request_id='a1'), first)
        self.meet.start('timing')
        report = self.seal(result)
        self.assertEqual([item['receipt_id'] for item in report['receipts']],
                         [first['receipt_id'], 'receipt-b0'])
        self.assertEqual(self.actuals(result), report['receipts'])

    def test_replace_pending_when_timing_down(self):
        result = self.prepare()
        self.issue(result, 'a0', 1)
        self.issue(result, 'b0', 2)
        self.meet.stop('timing')
        self.assertEqual(self.replace('a1', 'a0', status=503), {'error': 'result_pending'})
        self.awards('/receipt', 404, request_id='a1')
        self.meet.start('timing')
        replacement = self.replace('a1', 'a0')
        self.assertEqual(replacement['request_id'], 'a1')
        report = self.seal(result)
        self.assertEqual(report['receipts'][0]['receipt_id'], replacement['receipt_id'])

    def test_seal_pending_when_awards_down(self):
        result = self.prepare()
        self.issue(result, 'a0', 1)
        self.issue(result, 'b0', 2)
        self.meet.stop('awards')
        self.assertEqual(self.seal(result, 503), {'error': 'actuals_pending'})
        self.meet.start('awards')
        self.assertEqual([item['place'] for item in self.seal(result)['receipts']], [1, 2])

    def test_overlapping_replace_decides_first(self):
        result = self.prepare('V')
        self.issue(result, 'v-a0', 1)
        self.issue(result, 'v-b0', 2)
        with ThreadPoolExecutor(max_workers=1) as pool:
            with hold_success_reply(self.meet, 'awards', '/replace') as reached:
                pending = pool.submit(self.meet.post, 'awards', '/replace',
                                      {'request_id': 'v-a1', 'original_request_id': 'v-a0'})
                self.assertTrue(reached.wait(2), 'replacement did not reach the desk')
                sealed = self.seal(result)
            status, replacement = pending.result(timeout=6)
        self.assertEqual(status, 200)
        self.assertEqual([item['receipt_id'] for item in sealed['receipts']],
                         [replacement['receipt_id'], 'receipt-v-b0'])
        self.assertEqual(self.actuals(result), sealed['receipts'])

    def test_overlapping_seal_decides_first(self):
        result = self.prepare('W')
        original = self.issue(result, 'w-a0', 1)
        second = self.issue(result, 'w-b0', 2)
        with ThreadPoolExecutor(max_workers=1) as pool:
            with hold_success_reply(self.meet, 'awards', '/finalize') as reached:
                pending = pool.submit(self.meet.post, 'timing', '/seal',
                                      {'heat_id': 'W', 'result_id': result['result_id']})
                self.assertTrue(reached.wait(2), 'seal did not reach the awards desk')
                refused = self.replace('w-a1', 'w-a0', status=409)
            status, sealed = pending.result(timeout=6)
        self.assertEqual(status, 200)
        self.assertEqual(refused, {'error': 'seal_decided'})
        self.assertEqual(sealed['receipts'], [original, second])
        self.awards('/receipt', 404, request_id='w-a1')

    def test_lost_finalize_reply_replays(self):
        result = self.prepare()
        self.issue(result, 'a0', 1)
        self.issue(result, 'b0', 2)
        self.meet.drop_next_success('awards', '/finalize')
        self.assertEqual(self.seal(result, 503), {'error': 'actuals_pending'})
        self.timing('/report', 404, heat_id='R')
        sealed = self.seal(result)
        self.assertEqual([item['request_id'] for item in sealed['receipts']], ['a0', 'b0'])
        self.meet.reopen('timing')
        self.assertEqual(self.seal(result), sealed)
        self.assertEqual(self.timing('/report', heat_id='R'), sealed)

    def test_lost_seal_reply_then_replacement_rejected(self):
        result = self.prepare('L')
        self.issue(result, 'l-a0', 1)
        self.issue(result, 'l-b0', 2)
        self.meet.drop_next_success('timing', '/seal')
        with self.assertRaises(PeerUnavailable):
            self.meet.post('timing', '/seal',
                           {'heat_id': 'L', 'result_id': result['result_id']})
        self.assertEqual(self.replace('l-a1', 'l-a0', status=409), {'error': 'seal_decided'})
        sealed = self.seal(result)
        self.assertEqual(sealed, self.timing('/report', heat_id='L'))
        self.awards('/receipt', 404, request_id='l-a1')

    def test_missing_after_partial_seal_still_replaces(self):
        result = self.prepare(runners=('A', 'B', 'C'))
        self.issue(result, 'a0', 1)
        self.issue(result, 'b0', 2)
        first_short = self.seal(result, 409)
        self.assertEqual(first_short['missing_places'], [3])
        self.replace('a1', 'a0')
        self.issue(result, 'c0', 3)
        report = self.seal(result)
        self.assertEqual([item['request_id'] for item in report['receipts']],
                         ['a1', 'b0', 'c0'])
