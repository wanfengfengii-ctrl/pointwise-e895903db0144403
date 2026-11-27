import json
from dataclasses import asdict, dataclass

from judging.order import OfficialRow
from local_http import BusinessError, identifier


@dataclass(frozen=True)
class OfficialResult:
    result_id: str
    heat_id: str
    rows: tuple[OfficialRow, ...]


def initialize_result_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS official_results (
            result_id TEXT PRIMARY KEY NOT NULL,
            heat_id TEXT NOT NULL UNIQUE REFERENCES heats(heat_id),
            rows_json TEXT NOT NULL
        )
    ''')


def _decode(record):
    if record is None:
        return None
    rows = tuple(OfficialRow(**item) for item in json.loads(record['rows_json']))
    return OfficialResult(record['result_id'], record['heat_id'], rows)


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
    db.execute('INSERT INTO official_results (result_id, heat_id, rows_json) VALUES (?, ?, ?)',
               (result.result_id, result.heat_id, rows_json))
