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


def initialize_award_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS award_receipts (
            request_id TEXT PRIMARY KEY NOT NULL,
            receipt_id TEXT NOT NULL UNIQUE,
            result_id TEXT NOT NULL,
            place INTEGER NOT NULL CHECK (place > 0),
            payload TEXT NOT NULL,
            UNIQUE (result_id, place)
        )
    ''')


def _decode(row):
    return None if row is None else AwardReceipt(**json.loads(row['payload']))


def find_receipt(db, request_id):
    return _decode(db.execute('SELECT payload FROM award_receipts WHERE request_id = ?', (request_id,)).fetchone())


def find_receipt_by_place(db, result_id, place):
    row = db.execute('SELECT payload FROM award_receipts WHERE result_id = ? AND place = ?',
                     (result_id, place)).fetchone()
    return _decode(row)


def insert_receipt(db, receipt):
    db.execute('''
        INSERT INTO award_receipts (request_id, receipt_id, result_id, place, payload)
        VALUES (?, ?, ?, ?, ?)
    ''', (receipt.request_id, receipt.receipt_id, receipt.result_id, receipt.place,
          json.dumps(asdict(receipt))))


def list_result_receipts(db, result_id):
    rows = db.execute('SELECT payload FROM award_receipts WHERE result_id = ? ORDER BY place', (result_id,))
    return tuple(_decode(row) for row in rows)


def read_receipt(db, request_id):
    receipt = find_receipt(db, identifier(request_id, 'request_id'))
    if receipt is None:
        raise BusinessError(404, 'receipt_not_found')
    return receipt
