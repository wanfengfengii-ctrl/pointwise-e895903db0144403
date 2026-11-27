import json
from dataclasses import asdict

from closing.report import ClosingReport
from local_http import BusinessError, identifier


def initialize_closing_schema(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS closing_reports (
            heat_id TEXT PRIMARY KEY NOT NULL REFERENCES heats(heat_id),
            result_id TEXT NOT NULL REFERENCES official_results(result_id),
            snapshot TEXT NOT NULL
        )
    ''')


def find_report(db, heat_id):
    row = db.execute('SELECT snapshot FROM closing_reports WHERE heat_id = ?', (heat_id,)).fetchone()
    return None if row is None else json.loads(row['snapshot'])


def store_report(db, report: ClosingReport):
    db.execute('INSERT INTO closing_reports (heat_id, result_id, snapshot) VALUES (?, ?, ?)',
               (report.heat_id, report.result_id, json.dumps(asdict(report))))


def read_report(db, heat_id):
    report = find_report(db, identifier(heat_id, 'heat_id'))
    if report is None:
        raise BusinessError(404, 'report_not_found')
    return report
