import argparse
from contextlib import closing
from functools import partial

from awards.finalize import finalize_actuals
from awards.history import read_actuals
from awards.issue import issue_receipt
from awards.receipts import initialize_award_schema, read_receipt
from awards.replace import replace_receipt
from awards.result_client import ResultClient
from local_http import connect_db, json_server, operation


def _issue(db, *, result_client, **payload):
    return issue_receipt(db, result_client=result_client, **payload).to_wire()


def _replace(db, *, result_client, **payload):
    return replace_receipt(db, result_client=result_client, **payload).to_wire()


def _receipt(db, request_id):
    return read_receipt(db, request_id).to_wire()


def serve_awards(db_path, port, peer_url):
    result_client = ResultClient(peer_url)
    with closing(connect_db(db_path)) as db, db:
        initialize_award_schema(db)
    return json_server(port, db_path, {
        '/issue': operation(partial(_issue, result_client=result_client),
                            ('request_id', 'result_id', 'place', 'runner')),
        '/receipt': operation(_receipt, ('request_id',)),
        '/actuals': operation(read_actuals, ('result_id',)),
        '/replace': operation(partial(_replace, result_client=result_client),
                              ('request_id', 'original_request_id')),
        '/finalize': operation(finalize_actuals, ('result_id', 'places')),
    })


def main():
    parser = argparse.ArgumentParser(description='Liuan meet awards service')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', required=True, type=int)
    parser.add_argument('--peer', required=True, help='Timing service URL')
    args = parser.parse_args()
    with serve_awards(args.db, args.port, args.peer) as server:
        print(f'Awards http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
