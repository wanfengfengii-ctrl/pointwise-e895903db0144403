import http.client
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, is_dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class BusinessError(Exception):
    def __init__(self, status, code, **details):
        super().__init__(code)
        self.status = status
        self.body = {'error': code, **details}


class PeerUnavailable(Exception):
    pass


def require_fields(value, required, optional=()):
    if not isinstance(value, dict):
        raise BusinessError(400, 'expected_object')
    missing = sorted(set(required) - value.keys())
    unexpected = sorted(value.keys() - set(required) - set(optional))
    if missing or unexpected:
        raise BusinessError(400, 'invalid_fields', missing=missing, unexpected=unexpected)


def identifier(value, field):
    if type(value) is str and value.strip():
        try:
            value.encode('utf-8')
        except UnicodeError:
            pass
        else:
            return value
    raise BusinessError(400, 'invalid_identifier', field=field)


def integer(value, field, minimum=None):
    if type(value) is not int or (minimum is not None and value < minimum):
        raise BusinessError(400, 'invalid_integer', field=field)
    return value


def optional_identifier(value, field):
    return None if value is None else identifier(value, field)


def connect_db(path):
    connection = sqlite3.connect(path, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    return connection


def operation(handler, required, optional=()):
    def invoke(db, payload):
        require_fields(payload, required, optional)
        return handler(db, **payload)

    return invoke


def _json_default(value):
    if is_dataclass(value):
        return asdict(value)
    raise TypeError(f'Unsupported JSON value: {type(value).__name__}')


def json_server(port, db_path, routes):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def _send_json(self, status, body):
            encoded = json.dumps(body, default=_json_default, allow_nan=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(encoded)))
            self.end_headers()
            try:
                self.wfile.write(encoded)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _request_json(self):
            if self.headers.get_content_type() != 'application/json':
                raise BusinessError(415, 'expected_json')
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if length <= 0:
                    raise ValueError('empty body')
                raw = self.rfile.read(length)
                if len(raw) != length:
                    raise ValueError('incomplete body')
                return json.loads(raw.decode('utf-8'))
            except ValueError as exc:
                raise BusinessError(400, 'invalid_json') from exc

        def do_GET(self):
            self._send_json(405, {'error': 'post_required'})

        def do_POST(self):
            handler = routes.get(self.path)
            if handler is None:
                self._send_json(404, {'error': 'route_not_found'})
                return
            try:
                body = self._request_json()
                with closing(connect_db(db_path)) as db:
                    response = handler(db, body)
            except BusinessError as exc:
                self._send_json(exc.status, exc.body)
            else:
                self._send_json(200, response)

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def local_url(value):
    parts = urlsplit(value)
    port = parts.port
    if (parts.scheme != 'http' or port is None or port == 0
            or parts.netloc != f'127.0.0.1:{port}' or parts.path not in ('', '/')
            or parts.query or parts.fragment):
        raise ValueError('Use an http://127.0.0.1:PORT service URL')
    return f'http://127.0.0.1:{port}'


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def post_json(base_url, path, payload, *, timeout=3):
    request = Request(local_url(base_url) + path, data=json.dumps(payload).encode('utf-8'),
                      headers={'Content-Type': 'application/json'}, method='POST')
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    try:
        try:
            response = opener.open(request, timeout=timeout)
        except HTTPError as exc:
            response = exc
        with response:
            if response.headers.get_content_type() != 'application/json':
                raise PeerUnavailable('Peer did not return JSON')
            return response.code, json.loads(response.read().decode('utf-8'))
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise PeerUnavailable('Peer response unavailable') from exc
