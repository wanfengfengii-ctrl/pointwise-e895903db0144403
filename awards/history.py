from awards.receipts import list_result_receipts
from local_http import identifier


def read_actuals(db, result_id):
    identifier(result_id, 'result_id')
    return {'result_id': result_id,
            'receipts': [receipt.to_wire() for receipt in list_result_receipts(db, result_id)]}
