import json
from dataclasses import asdict, dataclass

from local_http import BusinessError, identifier


@dataclass(frozen=True)
class AwardReceipt:
    receipt_id: str
    request_id: str
    result_id: str
    heat_id: str
    place: int
    runner: str
    event_id: str
    finish_ms: int
    elapsed_ms: int
    photo_id: str | None
    replaces_receipt_id: str | None = None

    def to_wire(self):
        wire = asdict(self)
        if self.replaces_receipt_id is None:
            wire.pop('replaces_receipt_id')
        return wire


_TABLE_DDL = '''
    CREATE TABLE {name} (
        request_id TEXT PRIMARY KEY NOT NULL,
        receipt_id TEXT NOT NULL UNIQUE,
        result_id TEXT NOT NULL,
        place INTEGER NOT NULL CHECK (place > 0),
        payload TEXT NOT NULL,
        operation TEXT NOT NULL DEFAULT 'issue',
        original_request_id TEXT,
        superseded INTEGER NOT NULL DEFAULT 0
    )
'''


def _legacy_place_unique(db):
    for index in db.execute('PRAGMA index_list(award_receipts)'):
        if index['origin'] != 'u' or not index['unique']:
            continue
        columns = [info['name'] for info in db.execute(f"PRAGMA index_info('{index['name']}')")]
        if columns == ['result_id', 'place']:
            return True
    return False


def _rebuild_without_legacy_unique(db):
    if not _legacy_place_unique(db):
        return
    db.executescript(f'''
        {_TABLE_DDL.format(name='award_receipts_rebuilt')};
        INSERT INTO award_receipts_rebuilt
            (request_id, receipt_id, result_id, place, payload, operation,
             original_request_id, superseded)
        SELECT request_id, receipt_id, result_id, place, payload, operation,
               original_request_id, superseded FROM award_receipts;
        DROP TABLE award_receipts;
        ALTER TABLE award_receipts_rebuilt RENAME TO award_receipts;
    ''')


def initialize_award_schema(db):
    db.execute(_TABLE_DDL.format(name='IF NOT EXISTS award_receipts'))
    columns = {row['name'] for row in db.execute('PRAGMA table_info(award_receipts)')}
    for name, declaration in (('operation', "TEXT NOT NULL DEFAULT 'issue'"),
                              ('original_request_id', 'TEXT'),
                              ('superseded', 'INTEGER NOT NULL DEFAULT 0')):
        if name not in columns:
            db.execute(f'ALTER TABLE award_receipts ADD COLUMN {name} {declaration}')
    _rebuild_without_legacy_unique(db)
    db.execute('''
        CREATE TABLE IF NOT EXISTS receipt_freezes (
            result_id TEXT PRIMARY KEY NOT NULL,
            receipts_json TEXT NOT NULL
        )
    ''')
    db.execute('''
        CREATE UNIQUE INDEX IF NOT EXISTS award_active_place
        ON award_receipts (result_id, place) WHERE superseded = 0
    ''')
    db.execute('''
        CREATE UNIQUE INDEX IF NOT EXISTS award_replacement_place
        ON award_receipts (result_id, place) WHERE operation = 'replace'
    ''')


def _decode(row):
    return None if row is None else AwardReceipt(**json.loads(row['payload']))


def find_receipt_info(db, request_id):
    row = db.execute('''SELECT payload, operation, original_request_id FROM award_receipts
                        WHERE request_id = ?''', (request_id,)).fetchone()
    if row is None:
        return None
    return {'receipt': _decode(row), 'operation': row['operation'],
            'original_request_id': row['original_request_id']}


def find_receipt(db, request_id):
    info = find_receipt_info(db, request_id)
    return None if info is None else info['receipt']


def find_receipt_by_place(db, result_id, place):
    row = db.execute('''SELECT payload FROM award_receipts
                        WHERE result_id = ? AND place = ? AND superseded = 0
                        ORDER BY rowid DESC LIMIT 1''', (result_id, place)).fetchone()
    return _decode(row)


def has_replacement(db, result_id, place):
    return db.execute('''SELECT 1 FROM award_receipts
                         WHERE result_id = ? AND place = ? AND operation = 'replace'
                         LIMIT 1''', (result_id, place)).fetchone() is not None


def insert_receipt(db, receipt, *, operation='issue', original_request_id=None):
    db.execute('''
        INSERT INTO award_receipts (request_id, receipt_id, result_id, place, payload,
                                    operation, original_request_id, superseded)
        VALUES (?, ?, ?, ?, ?, ?, ?, 0)
    ''', (receipt.request_id, receipt.receipt_id, receipt.result_id, receipt.place,
          json.dumps(receipt.to_wire()), operation, original_request_id))


def supersede_receipt(db, receipt_id):
    db.execute('UPDATE award_receipts SET superseded = 1 WHERE receipt_id = ?', (receipt_id,))


def list_result_receipts(db, result_id):
    rows = db.execute('''SELECT payload FROM award_receipts
                         WHERE result_id = ? AND superseded = 0 ORDER BY place''', (result_id,))
    return tuple(_decode(row) for row in rows)


def read_receipt(db, request_id):
    receipt = find_receipt(db, identifier(request_id, 'request_id'))
    if receipt is None:
        raise BusinessError(404, 'receipt_not_found')
    return receipt
