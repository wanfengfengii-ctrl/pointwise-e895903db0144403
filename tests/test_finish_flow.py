import json

from local_http import PeerUnavailable
from sample_day import initialize_sample, load_sample
from tests.http_fixture import HTTPFlowTest


class FinishFlowTests(HTTPFlowTest):
    def set_heat(self, runners=('A', 'B')):
        return self.timing('/open', heat_id='R', runners=list(runners), start_ms=1000)

    def test_elapsed_and_replay(self):
        self.set_heat()
        punch = {'heat_id': 'R', 'runner': 'A', 'event_id': 'EA', 'finish_ms': 2400}
        expected = {**punch, 'elapsed_ms': 1400}
        self.assertEqual(self.timing('/punch', **punch), expected)
        self.assertEqual(self.timing('/punch', **punch), expected)
        self.assertEqual(self.timing('/provisional', heat_id='R'), {
            'heat_id': 'R', 'closed': False,
            'groups': [{'elapsed_ms': 1400, 'place': 1, 'events': [expected]}],
        })

    def test_open_registration(self):
        for roster, error in (([], 'invalid_roster'), (['A', 'A'], 'duplicate_runner')):
            with self.subTest(roster=roster):
                observed = self.timing('/open', 400, heat_id='R', runners=roster, start_ms=1000)
                self.assertEqual(observed['error'], error)
                self.timing('/provisional', 404, heat_id='R')
        for value in (True, 1000.0, None):
            with self.subTest(start=value):
                self.assertEqual(self.timing('/open', 400, heat_id='R', runners=['A'],
                                             start_ms=value)['error'], 'invalid_integer')
                self.timing('/provisional', 404, heat_id='R')
        opened = self.set_heat()
        self.meet.reopen('timing')
        self.assertEqual(self.set_heat(), opened)
        for roster, start in ((['B', 'A'], 1000), (['A', 'C'], 1000), (['A', 'B'], 1001)):
            self.assertEqual(self.timing('/open', 409, heat_id='R', runners=roster, start_ms=start),
                             {'error': 'heat_conflict'})
        self.assertEqual(self.set_heat(), opened)

    def test_punch_conflicts(self):
        self.set_heat()
        self.timing('/open', heat_id='S', runners=['A'], start_ms=1000)
        punch = {'heat_id': 'R', 'runner': 'A', 'event_id': 'EA', 'finish_ms': 2400}
        first = self.timing('/punch', **punch)
        for change in ({'heat_id': 'S'}, {'finish_ms': 2401}, {'runner': 'B'}):
            self.assertEqual(self.timing('/punch', 409, **(punch | change)), {'error': 'event_conflict'})
        self.assertEqual(self.timing('/punch', 409, **(punch | {'event_id': 'EA2'})),
                         {'error': 'runner_already_finished'})
        self.assertEqual(self.timing('/provisional', heat_id='R')['groups'][0]['events'], [first])
        self.assertEqual(self.timing('/provisional', heat_id='S')['groups'], [])

    def test_early_punch(self):
        self.set_heat()
        punch = {'heat_id': 'R', 'runner': 'A', 'event_id': 'EA'}
        self.assertEqual(self.timing('/punch', 409, **punch, finish_ms=999), {'error': 'finish_before_start'})
        self.assertEqual(self.timing('/punch', 400, **punch)['error'], 'invalid_fields')
        for value in ('1000', True, None, 1000.0):
            self.assertEqual(self.timing('/punch', 400, **punch, finish_ms=value)['error'], 'invalid_integer')
        self.assertEqual(self.timing('/provisional', heat_id='R')['groups'], [])

    def test_roster_isolation(self):
        self.set_heat(('A',))
        self.timing('/open', heat_id='S', runners=['B'], start_ms=1000)
        self.assertEqual(self.timing('/punch', 409, heat_id='R', runner='B', event_id='wrong', finish_ms=1000),
                         {'error': 'runner_not_registered'})
        self.assertEqual(self.timing('/punch', 404, heat_id='U', runner='B', event_id='unknown', finish_ms=1000),
                         {'error': 'heat_not_found'})
        event = self.timing('/punch', heat_id='S', runner='B', event_id='right', finish_ms=1000)
        self.assertEqual(event['elapsed_ms'], 0)
        self.assertEqual(self.timing('/provisional', heat_id='R')['groups'], [])
        group = self.timing('/provisional', heat_id='S')['groups']
        self.assertEqual(group, [{'elapsed_ms': 0, 'place': 1, 'events': [event]}])

    def test_millisecond_precision(self):
        self.set_heat(('A', 'B', 'C'))
        for runner, time in (('C', 2401), ('B', 2400), ('A', 2400)):
            self.timing('/punch', heat_id='R', runner=runner, event_id=f'E{runner}', finish_ms=time)
        fixed = self.timing('/provisional', heat_id='R', close=True)
        actual = [[g['place'], g['elapsed_ms'], [event['runner'] for event in g['events']]] for g in fixed['groups']]
        expected = [[1, 1400, ['A', 'B']], [3, 1401, ['C']]]
        self.assertEqual(actual, expected)
        result = self.timing('/publish', heat_id='R', rulings=[{'elapsed_ms': 1400, 'photo_id': 'P', 'order': ['B', 'A']}])
        order = [row['runner'] for row in result['rows']]
        self.assertEqual(order, ['B', 'A', 'C'])
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v1.millisecond_precision',
            'input': {'start_ms': 1000, 'finish_ms': {'A': 2400, 'B': 2400, 'C': 2401}, 'photo_order': ['B', 'A']},
            'expected': expected, 'actual': actual,
            'downstream_expected': ['B', 'A', 'C'], 'downstream_actual': order,
            'code_paths': ['finish/elapsed.py', 'finish/readout.py', 'judging/photos.py', 'judging/order.py'],
            'oracle': 'Manual integer subtraction and one plus the number of faster finishers. The photo only reverses the two equal times.',
        }, sort_keys=True))

    def test_capture_boundary(self):
        self.timing('/provisional', 404, heat_id='U')
        self.timing('/provisional', 404, heat_id='U', close=True)
        self.set_heat()
        self.assertEqual(self.timing('/provisional', heat_id='R'), {'heat_id': 'R', 'closed': False, 'groups': []})
        fixed = self.timing('/provisional', heat_id='R', close=True)
        self.assertEqual(fixed, {'heat_id': 'R', 'closed': True, 'groups': []})
        self.assertEqual(self.timing('/provisional', heat_id='R', close=True), fixed)
        self.assertEqual(self.timing('/punch', 409, heat_id='R', runner='A', event_id='EA', finish_ms=2400),
                         {'error': 'capture_closed'})
        self.assertEqual(self.timing('/provisional', heat_id='R'), fixed)

    def test_replay_after_close(self):
        self.set_heat()
        punch = {'heat_id': 'R', 'runner': 'A', 'event_id': 'EA', 'finish_ms': 2400}
        self.meet.drop_next_success('timing', '/punch')
        with self.assertRaises(PeerUnavailable):
            self.meet.post('timing', '/punch', punch)
        fixed = self.timing('/provisional', heat_id='R', close=True)
        self.meet.reopen('timing')
        event = self.timing('/punch', **punch)
        self.assertEqual(event, {**punch, 'elapsed_ms': 1400})
        self.assertEqual(fixed['groups'], [{'elapsed_ms': 1400, 'place': 1, 'events': [event]}])
        self.assertEqual(self.timing('/punch', 409, heat_id='R', runner='B', event_id='EB', finish_ms=2500),
                         {'error': 'capture_closed'})
        self.assertEqual(self.timing('/provisional', heat_id='R'), fixed)

    def test_sample_reload(self):
        sample = load_sample()
        url = self.meet.url('timing')
        self.assertEqual(initialize_sample(url, sample), sample['open'])
        self.timing('/punch', **sample['punches'][0])
        fixed = self.timing('/provisional', heat_id='R')
        self.assertEqual(initialize_sample(url, sample), sample['open'])
        self.assertEqual(self.timing('/provisional', heat_id='R'), fixed)

    def test_sample_reload_keeps_different_existing_heat(self):
        existing = self.timing('/open', heat_id='R', runners=['X', 'Y'], start_ms=700)
        punch = self.timing('/punch', heat_id='R', runner='Y', event_id='ey', finish_ms=701)
        self.meet.reopen('timing')
        self.assertEqual(initialize_sample(self.meet.url('timing'), load_sample()),
                         {'heat_id': 'R', 'existing_registration_kept': True})
        self.assertEqual(self.timing('/open', **existing), existing)
        self.assertEqual(self.timing('/provisional', heat_id='R')['groups'][0]['events'], [punch])
