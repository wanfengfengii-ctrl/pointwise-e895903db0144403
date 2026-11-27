import json
from dataclasses import asdict, dataclass

from judging.order import OfficialRow
from local_http import BusinessError, identifier


@dataclass(frozen=True)
class OfficialResult:
    result_id: str
    heat_id: str
    rows: tuple[OfficialRow, ...]
    replaceable: bool = False

    def to_wire(self):
        wire = {
            'result_id': self.result_id,
            'heat_id': self.heat_id,
            'rows': [asdict(row) for row in self.rows],
        }
        if self.replaceable:
            wire['replaceable'] = True
        return wire


def initialize_result_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS official_results (
            result_id TEXT PRIMARY KEY NOT NULL,
            heat_id TEXT NOT NULL UNIQUE REFERENCES heats(heat_id),
            rows_json TEXT NOT NULL,
            replaceable INTEGER NOT NULL DEFAULT 0
        )
    ''')
    columns = {row['name'] for row in db.execute('PRAGMA table_info(official_results)')}
    if 'replaceable' not in columns:
        db.execute('ALTER TABLE official_results ADD COLUMN replaceable INTEGER NOT NULL DEFAULT 0')


def _decode(record):
    if record is None:
        return None
    rows = tuple(OfficialRow(**item) for item in json.loads(record['rows_json']))
    keys = record.keys()
    replaceable = bool(record['replaceable']) if 'replaceable' in keys else False
    return OfficialResult(record['result_id'], record['heat_id'], rows, replaceable)


def find_result(db, result_id):
    return _decode(db.execute('SELECT * FROM official_results WHERE result_id = ?', (result_id,)).fetchone())


def find_result_for_heat(db, heat_id):
    return _decode(db.execute('SELECT * FROM official_results WHERE heat_id = ?', (heat_id,)).fetchone())


def read_result(db, result_id):
    result = find_result(db, identifier(result_id, 'result_id'))
    if result is None:
        raise BusinessError(404, 'result_not_found')
    return result


def insert_result(db, result):
    rows_json = json.dumps([asdict(row) for row in result.rows])
    db.execute('INSERT INTO official_results (result_id, heat_id, rows_json, replaceable) VALUES (?, ?, ?, ?)',
               (result.result_id, result.heat_id, rows_json, 1 if result.replaceable else 0))
