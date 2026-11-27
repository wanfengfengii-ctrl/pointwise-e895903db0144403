from tests.http_fixture import HTTPFlowTest


class ResultFlowTests(HTTPFlowTest):
    def prepare(self, finishes, *, close=True):
        self.timing('/open', heat_id='R', runners=list(finishes), start_ms=1000)
        for runner, finish_ms in finishes.items():
            self.timing('/punch', heat_id='R', runner=runner, event_id=f'E{runner}', finish_ms=finish_ms)
        return self.timing('/provisional', heat_id='R', close=close)

    def two_photos(self):
        return [
            {'elapsed_ms': 1400, 'photo_id': 'P01', 'order': ['B', 'A']},
            {'elapsed_ms': 1401, 'photo_id': 'P02', 'order': ['D', 'C']},
        ]

    def test_photo_resolves_tie(self):
        self.prepare({'A': 2400, 'B': 2400})
        result = self.timing('/publish', heat_id='R', rulings=self.two_photos()[:1])
        self.assertEqual(result['rows'], [
            {'place': 1, 'runner': 'B', 'event_id': 'EB', 'finish_ms': 2400, 'elapsed_ms': 1400, 'photo_id': 'P01'},
            {'place': 2, 'runner': 'A', 'event_id': 'EA', 'finish_ms': 2400, 'elapsed_ms': 1400, 'photo_id': 'P01'},
        ])
        self.assertEqual(self.timing('/result', result_id=result['result_id']), result)

    def test_photo_rejects_wrong_group(self):
        provisional = self.prepare({'A': 2400, 'B': 2400, 'C': 2500})
        wrong = [{'elapsed_ms': 1400, 'photo_id': 'P01', 'order': ['A', 'C']}]
        self.assertEqual(self.timing('/publish', 409, heat_id='R', rulings=wrong)['error'], 'photo_members_mismatch')
        self.assertEqual(self.timing('/provisional', heat_id='R'), provisional)
        self.timing('/publish', heat_id='R', rulings=self.two_photos()[:1])

    def test_no_tie(self):
        self.prepare({'A': 2500, 'B': 2400})
        result = self.timing('/publish', heat_id='R')
        actual = [(row['place'], row['runner'], row['elapsed_ms'], row['photo_id']) for row in result['rows']]
        self.assertEqual(actual, [(1, 'B', 1400, None), (2, 'A', 1500, None)])
        self.assertEqual(self.timing('/publish', heat_id='R', rulings=[]), result)

    def test_publication_replay(self):
        self.prepare({'A': 2400, 'B': 2400, 'C': 2401, 'D': 2401})
        rulings = self.two_photos()
        first = self.timing('/publish', heat_id='R', rulings=rulings)
        self.meet.reopen('timing')
        self.assertEqual(self.timing('/publish', heat_id='R', rulings=rulings[::-1]), first)
        changed = [rulings[0] | {'photo_id': 'P03'}, rulings[1]]
        self.assertEqual(self.timing('/publish', 409, heat_id='R', rulings=changed),
                         {'error': 'publication_conflict'})
        self.assertEqual(self.timing('/result', result_id=first['result_id']), first)

    def test_photo_sources(self):
        self.prepare({'A': 2400, 'B': 2400, 'C': 2401, 'D': 2401, 'E': 2610})
        result = self.timing('/publish', heat_id='R', rulings=self.two_photos())
        self.meet.reopen('timing')
        stored = self.timing('/result', result_id=result['result_id'])
        actual = [(r['place'], r['runner'], r['event_id'], r['finish_ms'], r['elapsed_ms'], r['photo_id'])
                  for r in stored['rows']]
        self.assertEqual(actual, [
            (1, 'B', 'EB', 2400, 1400, 'P01'), (2, 'A', 'EA', 2400, 1400, 'P01'),
            (3, 'D', 'ED', 2401, 1401, 'P02'), (4, 'C', 'EC', 2401, 1401, 'P02'),
            (5, 'E', 'EE', 2610, 1610, None),
        ])
        self.assertEqual(stored, result)

    def test_group_coverage(self):
        fixed = self.prepare({'A': 2400, 'B': 2400, 'C': 2401, 'D': 2401})
        first, second = self.two_photos()
        cases = [
            ([first], 'missing_photo_groups'),
            ([first, first, second], 'duplicate_photo_group'),
            ([first | {'order': ['A', 'A']}, second], 'photo_members_mismatch'),
            ([first | {'order': ['A', 'C']}, second | {'order': ['B', 'D']}], 'photo_members_mismatch'),
            ([first | {'order': ['A', 'B', 'C', 'D']}, second], 'photo_members_mismatch'),
            ([first, second | {'elapsed_ms': 1450}], 'unexpected_photo_group'),
        ]
        for rulings, error in cases:
            with self.subTest(error=error, rulings=rulings):
                self.assertEqual(self.timing('/publish', 409, heat_id='R', rulings=rulings)['error'], error)
                self.assertEqual(self.timing('/provisional', heat_id='R'), fixed)
        result = self.timing('/publish', heat_id='R', rulings=[first, second])
        self.assertEqual([row['runner'] for row in result['rows']], ['B', 'A', 'D', 'C'])

    def test_publish_boundary(self):
        self.prepare({}, close=False) if False else self.timing('/open', heat_id='R', runners=['A'], start_ms=1000)
        self.assertEqual(self.timing('/publish', 409, heat_id='R'), {'error': 'capture_open'})
        self.timing('/provisional', heat_id='R', close=True)
        self.assertEqual(self.timing('/publish', 409, heat_id='R'), {'error': 'no_finishers'})
        self.timing('/result', 404, result_id='result-R')

    def test_result_lookup(self):
        self.assertEqual(self.timing('/result', 404, result_id='unknown'), {'error': 'result_not_found'})
