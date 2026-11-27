import json

from tests.http_fixture import HTTPFlowTest


class ClosingFlowTests(HTTPFlowTest):
    def prepare(self, heat='R', runners=('A', 'B')):
        self.timing('/open', heat_id=heat, runners=list(runners), start_ms=1000)
        for place, runner in enumerate(runners, 1):
            self.timing('/punch', heat_id=heat, runner=runner, event_id=f'{heat}-{runner}', finish_ms=2400 + place)
        self.timing('/provisional', heat_id=heat, close=True)
        return self.timing('/publish', heat_id=heat)

    def issue(self, result, place, runner):
        return self.awards('/issue', request_id=f'{result["heat_id"]}-award-{runner}',
                           result_id=result['result_id'], place=place, runner=runner)

    def seal(self, result, status=200):
        return self.timing('/seal', status, heat_id=result['heat_id'], result_id=result['result_id'])

    def test_unissued_place_blocks_seal(self):
        result = self.prepare()
        self.issue(result, 1, 'A')
        self.assertEqual(self.seal(result, 409), {'error': 'missing_awards', 'missing_places': [2]})
        self.assertEqual(self.timing('/report', 404, heat_id='R'), {'error': 'report_not_found'})

    def test_non_prefix_actuals(self):
        result = self.prepare(runners=('A', 'B', 'C'))
        second = self.issue(result, 2, 'B')
        actuals = self.awards('/actuals', result_id=result['result_id'])['receipts']
        self.assertEqual(actuals, [second])
        shortfall = self.seal(result, 409)
        self.assertEqual(shortfall, {'error': 'missing_awards', 'missing_places': [1, 3]})
        self.timing('/report', 404, heat_id='R')
        first = self.issue(result, 1, 'A')
        third = self.issue(result, 3, 'C')
        self.assertEqual(self.seal(result)['receipts'], [first, second, third])
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v7.non_prefix_actuals',
            'input': {'official_order': ['A', 'B', 'C'], 'requests_before_seal': [{'runner': 'B', 'place': 2}]},
            'expected': [2], 'actual': [receipt['place'] for receipt in actuals],
            'downstream_expected': [1, 3], 'downstream_actual': shortfall['missing_places'],
            'code_paths': ['awards/history.py', 'closing/reconcile.py', 'closing/seal.py'],
            'oracle': 'From places 1, 2 and 3 remove only the actual place 2.',
        }, sort_keys=True))

    def test_result_scope(self):
        first_result = self.prepare('R')
        second_result = self.prepare('S')
        other_award = self.issue(second_result, 1, 'A')
        self.assertEqual(self.awards('/actuals', result_id=first_result['result_id'])['receipts'], [])
        self.assertEqual(self.awards('/actuals', result_id=second_result['result_id'])['receipts'], [other_award])
        self.assertEqual(self.seal(first_result, 409)['missing_places'], [1, 2])
        self.assertEqual(self.timing('/seal', 409, heat_id='R', result_id=second_result['result_id']),
                         {'error': 'result_heat_mismatch'})
        self.timing('/report', 404, heat_id='R')

    def test_awards_unavailable(self):
        result = self.prepare()
        self.issue(result, 1, 'A')
        self.issue(result, 2, 'B')
        self.meet.stop('awards')
        self.assertEqual(self.seal(result, 503), {'error': 'actuals_pending'})
        self.timing('/report', 404, heat_id='R')
        self.meet.start('awards')
        self.assertEqual([item['place'] for item in self.seal(result)['receipts']], [1, 2])

    def test_sealed_book_reopens(self):
        result = self.prepare()
        second = self.issue(result, 2, 'B')
        first = self.issue(result, 1, 'A')
        expected = {'heat_id': 'R', 'result_id': result['result_id'], 'result': result, 'receipts': [first, second]}
        self.assertEqual(self.seal(result), expected)
        self.meet.stop('awards')
        self.meet.reopen('timing')
        self.assertEqual(self.timing('/report', heat_id='R'), expected)

    def test_seal_replay(self):
        result = self.prepare(runners=('A',))
        receipt = self.issue(result, 1, 'A')
        original = self.seal(result)
        self.assertEqual(original['receipts'], [receipt])
        self.assertEqual(self.seal(result), original)
        self.meet.stop('awards')
        self.meet.reopen('timing')
        self.assertEqual(self.seal(result), original)
