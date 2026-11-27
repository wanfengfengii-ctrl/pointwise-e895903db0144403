import json
from dataclasses import dataclass

from heats.roster import Roster


@dataclass(frozen=True)
class HeatRecord:
    heat_id: str
    roster: Roster
    start_ms: int

    def to_wire(self):
        return {'heat_id': self.heat_id, 'runners': self.roster.runners, 'start_ms': self.start_ms}


def initialize_heat_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS heats (
            heat_id TEXT PRIMARY KEY NOT NULL,
            runners_json TEXT NOT NULL,
            start_ms TEXT NOT NULL
        )
    ''')


def find_heat(db, heat_id):
    row = db.execute('SELECT runners_json, start_ms FROM heats WHERE heat_id = ?', (heat_id,)).fetchone()
    if row is None:
        return None
    return HeatRecord(heat_id, Roster(tuple(json.loads(row['runners_json']))), int(row['start_ms']))


def insert_open_heat(db, record):
    db.execute('INSERT INTO heats (heat_id, runners_json, start_ms) VALUES (?, ?, ?)',
               (record.heat_id, json.dumps(record.roster.runners), str(record.start_ms)))
