from concurrent.futures import ThreadPoolExecutor

from local_http import PeerUnavailable
from tests.http_fixture import HTTPFlowTest


class AwardFlowTests(HTTPFlowTest):
    def setUp(self):
        super().setUp()
        self.timing('/open', heat_id='R', runners=['A', 'B'], start_ms=1000)
        self.timing('/punch', heat_id='R', runner='A', event_id='EA', finish_ms=2400)
        self.timing('/punch', heat_id='R', runner='B', event_id='EB', finish_ms=2400)
        self.timing('/provisional', heat_id='R', close=True)
        result = self.timing('/publish', heat_id='R', rulings=[{'elapsed_ms': 1400, 'photo_id': 'P01', 'order': ['A', 'B']}])
        self.result_id = result['result_id']
        self.first = {'request_id': 'Q1', 'result_id': self.result_id, 'place': 1, 'runner': 'A'}

    def actuals(self):
        return self.awards('/actuals', result_id=self.result_id)['receipts']

    def test_online_issue_and_local_readback(self):
        self.meet.drop_next_success('awards', '/issue')
        with self.assertRaises(PeerUnavailable):
            self.meet.post('awards', '/issue', self.first)
        self.meet.stop('timing')
        self.meet.reopen('awards')
        saved = self.awards('/receipt', request_id='Q1')
        self.assertEqual(saved, {**self.first, 'receipt_id': 'receipt-Q1', 'heat_id': 'R',
                                 'event_id': 'EA', 'finish_ms': 2400, 'elapsed_ms': 1400, 'photo_id': 'P01'})
        self.assertEqual(self.awards('/issue', **self.first), saved)
        self.assertEqual(self.actuals(), [saved])

    def test_wrong_runner_and_offline_first_issue(self):
        self.assertEqual(self.awards('/issue', 409, **(self.first | {'runner': 'X'})),
                         {'error': 'runner_not_at_place'})
        self.meet.stop('timing')
        self.assertEqual(self.awards('/issue', 503, **self.first), {'error': 'result_pending'})
        self.assertEqual(self.awards('/receipt', 404, request_id='Q1'), {'error': 'receipt_not_found'})
        self.assertEqual(self.actuals(), [])

    def test_offline_retry(self):
        self.meet.stop('timing')
        self.assertEqual(self.awards('/issue', 503, **self.first), {'error': 'result_pending'})
        self.awards('/receipt', 404, request_id='Q1')
        self.assertEqual(self.actuals(), [])
        self.meet.reopen('awards')
        self.meet.start('timing')
        issued = self.awards('/issue', **self.first)
        self.assertEqual((issued['place'], issued['runner']), (1, 'A'))
        self.assertEqual(self.awards('/issue', **self.first), issued)
        self.assertEqual(self.actuals(), [issued])

    def test_rank_identity(self):
        official = self.timing('/result', result_id=self.result_id)
        self.assertEqual([row['runner'] for row in official['rows']], ['A', 'B'])
        self.assertEqual(self.awards('/issue', 409, **(self.first | {'runner': 'B'})),
                         {'error': 'runner_not_at_place'})
        self.assertEqual(self.actuals(), [])
        receipt = self.awards('/issue', **self.first)
        self.assertEqual(receipt['runner'], 'A')
        self.assertEqual(self.actuals(), [receipt])

    def test_request_conflict(self):
        issued = self.awards('/issue', **self.first)
        self.meet.reopen('awards')
        self.assertEqual(self.awards('/issue', 409, **(self.first | {'place': 2, 'runner': 'B'})),
                         {'error': 'request_conflict'})
        self.assertEqual(self.awards('/receipt', request_id='Q1'), issued)
        self.assertEqual(self.actuals(), [issued])

    def test_place_conflict(self):
        other = self.first | {'request_id': 'Q2'}
        with ThreadPoolExecutor(max_workers=1) as pool:
            with self.meet.hold_next('timing', '/result') as in_flight:
                delayed = pool.submit(self.meet.post, 'awards', '/issue', self.first)
                self.assertTrue(in_flight.entered.wait(2), 'First application did not reach the timing relay')
                winner = self.awards('/issue', **other)
            self.assertEqual(delayed.result(timeout=6), (409, {'error': 'place_already_issued'}))
        self.meet.reopen('awards')
        self.assertEqual(self.awards('/issue', **other), winner)
        self.awards('/receipt', 404, request_id='Q1')
        self.assertEqual(self.actuals(), [winner])

    def test_result_lookup_and_request_types(self):
        self.assertEqual(self.awards('/issue', 404, **(self.first | {'result_id': 'missing'})),
                         {'error': 'result_not_found'})
        self.assertEqual(self.awards('/issue', 409, **(self.first | {'place': 3})),
                         {'error': 'place_not_in_result'})
        for place in (True, '1', 0):
            self.assertEqual(self.awards('/issue', 400, **(self.first | {'place': place}))['error'], 'invalid_integer')
        self.assertEqual(self.awards('/actuals', 400, result_id=None)['error'], 'invalid_identifier')
        self.assertEqual(self.actuals(), [])
