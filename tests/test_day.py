import json

from sample_day import initialize_sample, load_sample
from tests.http_fixture import HTTPFlowTest


class DayFlowTests(HTTPFlowTest):
    def run_day(self, *, photo_id, request_prefix):
        sample = load_sample()
        opened = initialize_sample(self.meet.url('timing'), sample)
        self.assertEqual(opened, sample['open'])
        first_events = [self.timing('/punch', **event) for event in sample['punches']]
        self.assertEqual(self.timing('/punch', **sample['punches'][0]), first_events[0])
        provisional = self.timing('/provisional', heat_id='R')
        closed = self.timing('/provisional', heat_id='R', close=True)
        self.assertEqual(provisional | {'closed': True}, closed)
        groups = [[g['place'], g['elapsed_ms'], [e['runner'] for e in g['events']]] for g in closed['groups']]
        self.assertEqual(groups, [[1, 1400, ['A', 'B']], [3, 1601, ['C']], [4, 1999, ['D']]])
        rulings = [sample['rulings'][0] | {'photo_id': photo_id}]
        result = self.timing('/publish', heat_id='R', rulings=rulings)
        result_id = result['result_id']
        expected_rows = [
            {'place': 1, 'runner': 'B', 'event_id': 'R-B', 'finish_ms': 2400, 'elapsed_ms': 1400, 'photo_id': photo_id},
            {'place': 2, 'runner': 'A', 'event_id': 'R-A', 'finish_ms': 2400, 'elapsed_ms': 1400, 'photo_id': photo_id},
            {'place': 3, 'runner': 'C', 'event_id': 'R-C', 'finish_ms': 2601, 'elapsed_ms': 1601, 'photo_id': None},
            {'place': 4, 'runner': 'D', 'event_id': 'R-D', 'finish_ms': 2999, 'elapsed_ms': 1999, 'photo_id': None},
        ]
        self.assertEqual(result['rows'], expected_rows)
        self.assertEqual(self.timing('/result', result_id=result_id), result)

        def deliver(requests):
            receipts = []
            for fields in requests:
                request = fields | {'result_id': result_id, 'request_id': request_prefix + fields['request_id']}
                receipt = self.awards('/issue', **request)
                row = expected_rows[fields['place'] - 1]
                self.assertEqual(receipt, {**row, 'result_id': result_id, 'heat_id': 'R',
                                           'request_id': request['request_id'], 'receipt_id': f'receipt-{request["request_id"]}'})
                self.assertEqual(self.awards('/receipt', request_id=request['request_id']), receipt)
                receipts.append(receipt)
            return receipts

        first, third = deliver(sample['first_awards'])
        self.assertEqual(self.awards('/actuals', result_id=result_id)['receipts'], [first, third])
        shortfall = self.timing('/seal', 409, heat_id='R', result_id=result_id)
        self.assertEqual(shortfall, {'error': 'missing_awards', 'missing_places': [2, 4]})
        self.timing('/report', 404, heat_id='R')
        second, fourth = deliver(sample['remaining_awards'])
        receipts = [first, second, third, fourth]
        report = self.timing('/seal', heat_id='R', result_id=result_id)
        self.assertEqual(report, {'heat_id': 'R', 'result_id': result_id, 'result': result, 'receipts': receipts})
        return sample, report, expected_rows, shortfall

    def test_sample_day(self):
        sample, report, expected_rows, shortfall = self.run_day(photo_id='P01', request_prefix='')
        self.meet.stop('awards')
        self.meet.reopen('timing')
        reread = self.timing('/report', heat_id='R')
        self.assertEqual(reread, report)
        public = [(row['runner'], row['elapsed_ms'], row['photo_id']) for row in expected_rows]
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v3', 'input': {'open': sample['open'], 'punches': sample['punches'], 'rulings': sample['rulings']},
            'expected': public,
            'actual': [(row['runner'], row['elapsed_ms'], row['photo_id']) for row in reread['result']['rows']],
            'downstream_expected': {'missing_before_fill': [2, 4], 'sealed_order': ['B', 'A', 'C', 'D']},
            'downstream_actual': {'missing_before_fill': shortfall['missing_places'],
                                  'sealed_order': [receipt['runner'] for receipt in reread['receipts']]},
            'code_paths': ['finish/elapsed.py', 'judging/order.py', 'judging/results.py',
                           'awards/issue.py', 'closing/reconcile.py', 'closing/readback.py'],
            'oracle': 'Subtract 1000 ms, apply the photo to the 1400 ms pair, then compare the fixed places with the two initial awards.',
        }, sort_keys=True))

    def test_sample_reload_after_seal(self):
        sample, report, _, _ = self.run_day(photo_id='FIELD-P', request_prefix='field-')
        self.assertEqual(initialize_sample(self.meet.url('timing'), sample), sample['open'])
        self.meet.reopen('timing')
        self.meet.reopen('awards')
        result_id = report['result_id']
        self.assertEqual(self.timing('/result', result_id=result_id), report['result'])
        receipts = self.awards('/actuals', result_id=result_id)['receipts']
        self.assertEqual(receipts, report['receipts'])
        reread = self.timing('/report', heat_id='R')
        self.assertEqual(reread, report)
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v8.sample_reload',
            'input': {'heat_id': 'R', 'field_photo_id': 'FIELD-P', 'field_request_prefix': 'field-',
                      'sample_photo_id': sample['rulings'][0]['photo_id']},
            'expected': {'photos': ['FIELD-P', 'FIELD-P', None, None], 'receipt_count': 4},
            'actual': {'photos': [row['photo_id'] for row in reread['result']['rows']], 'receipt_count': len(receipts)},
            'downstream_expected': ['field-day-B', 'field-day-A', 'field-day-C', 'field-day-D'],
            'downstream_actual': [receipt['request_id'] for receipt in reread['receipts']],
            'code_paths': ['heats/start.py', 'judging/results.py', 'awards/history.py', 'closing/readback.py'],
            'oracle': 'Use the field photo and request identifiers supplied during the original day, and compare the entire report before and after reopen.',
        }, sort_keys=True))
