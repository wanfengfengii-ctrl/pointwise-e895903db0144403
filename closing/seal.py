from closing.actuals_client import ActualsUnavailable
from closing.readback import find_report, store_report
from closing.reconcile import reconcile_actuals
from closing.report import build_report
from judging.results import read_result
from local_http import BusinessError, identifier


def seal_heat(db, heat_id, result_id, *, actuals_client):
    identifier(heat_id, 'heat_id')
    result = read_result(db, result_id)
    if result.heat_id != heat_id:
        raise BusinessError(409, 'result_heat_mismatch')
    existing = find_report(db, heat_id)
    if existing is not None:
        return existing
    places = tuple(row.place for row in result.rows)
    try:
        frozen = actuals_client.finalize(result.result_id, places)
        reconciled = reconcile_actuals(result, frozen.receipts)
        missing = tuple(sorted(set(frozen.missing_places) | set(reconciled.missing_places)))
    except ActualsUnavailable as exc:
        raise BusinessError(503, 'actuals_pending') from exc
    if missing:
        raise BusinessError(409, 'missing_awards', missing_places=list(missing))

    with db:
        db.execute('BEGIN IMMEDIATE')
        existing = find_report(db, heat_id)
        if existing is not None:
            return existing
        store_report(db, build_report(result, reconciled))
        return find_report(db, heat_id)
