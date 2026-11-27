from dataclasses import dataclass


@dataclass(frozen=True)
class FinishEvent:
    event_id: str
    heat_id: str
    runner: str
    finish_ms: int
    elapsed_ms: int


def initialize_finish_schema(db):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS finish_events (
            event_id TEXT PRIMARY KEY NOT NULL,
            heat_id TEXT NOT NULL REFERENCES heats(heat_id),
            runner TEXT NOT NULL,
            finish_ms TEXT NOT NULL,
            elapsed_ms TEXT NOT NULL,
            UNIQUE (heat_id, runner)
        );
        CREATE TABLE IF NOT EXISTS capture_closures (
            heat_id TEXT PRIMARY KEY NOT NULL REFERENCES heats(heat_id)
        );
    ''')


def _decode(row):
    return FinishEvent(row['event_id'], row['heat_id'], row['runner'],
                       int(row['finish_ms']), int(row['elapsed_ms']))


def find_finish_event(db, event_id):
    row = db.execute('SELECT * FROM finish_events WHERE event_id = ?', (event_id,)).fetchone()
    return None if row is None else _decode(row)


def find_runner_finish(db, heat_id, runner):
    row = db.execute('SELECT * FROM finish_events WHERE heat_id = ? AND runner = ?',
                     (heat_id, runner)).fetchone()
    return None if row is None else _decode(row)


def insert_finish_event(db, event):
    db.execute('''
        INSERT INTO finish_events (event_id, heat_id, runner, finish_ms, elapsed_ms)
        VALUES (?, ?, ?, ?, ?)
    ''', (event.event_id, event.heat_id, event.runner, str(event.finish_ms), str(event.elapsed_ms)))


def read_finish_events(db, heat_id):
    rows = db.execute('SELECT * FROM finish_events WHERE heat_id = ?', (heat_id,))
    return tuple(_decode(row) for row in rows)


def is_capture_closed(db, heat_id):
    return db.execute('SELECT 1 FROM capture_closures WHERE heat_id = ?', (heat_id,)).fetchone() is not None


def record_capture_close(db, heat_id):
    db.execute('INSERT INTO capture_closures (heat_id) VALUES (?)', (heat_id,))
