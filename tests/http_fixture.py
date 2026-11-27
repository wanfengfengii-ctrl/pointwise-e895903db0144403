import http.client
import unittest
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread

from awards.awards_http import serve_awards
from heats.timing_http import serve_timing
from local_http import post_json


class _Worker:
    def __init__(self, server):
        self.server = server
        self.thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        self.thread.start()

    @property
    def address(self):
        return self.server.server_address

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


class _Delivery:
    def __init__(self):
        self.entered = Event()
        self.release = Event()


class _Relay:
    def __init__(self):
        self._lock = Lock()
        self._target = None
        self._held = {}
        self._drop = set()
        relay = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_POST(self):
                relay._forward(self)

        self._worker = _Worker(ThreadingHTTPServer(('127.0.0.1', 0), Handler))
        host, port = self._worker.address
        self.url = f'http://{host}:{port}'

    def close(self):
        self._worker.close()

    def attach(self, address):
        with self._lock:
            self._target = address

    def drop_next_success(self, path):
        with self._lock:
            self._drop.add(path)

    @contextmanager
    def hold_next(self, path):
        delivery = _Delivery()
        with self._lock:
            if path in self._held:
                raise RuntimeError(f'Already holding a delivery for {path}')
            self._held[path] = delivery
        try:
            yield delivery
        finally:
            delivery.release.set()
            with self._lock:
                if self._held.get(path) is delivery:
                    del self._held[path]

    def _forward(self, request):
        body = request.rfile.read(int(request.headers['Content-Length']))
        with self._lock:
            delivery = self._held.pop(request.path, None)
        if delivery is not None:
            delivery.entered.set()
            if not delivery.release.wait(5):
                return
        with self._lock:
            target = self._target
        if target is None:
            return
        upstream = http.client.HTTPConnection(*target, timeout=5)
        try:
            upstream.request('POST', request.path, body=body,
                             headers={'Content-Type': request.headers['Content-Type']})
            response = upstream.getresponse()
            status = response.status
            content_type = response.getheader('Content-Type')
            payload = response.read()
        except (OSError, http.client.HTTPException):
            return
        finally:
            upstream.close()
        with self._lock:
            if 200 <= status < 300 and request.path in self._drop:
                self._drop.remove(request.path)
                return
        request.send_response(status)
        request.send_header('Content-Type', content_type)
        request.send_header('Content-Length', str(len(payload)))
        request.end_headers()
        try:
            request.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass


class LocalMeet:
    def __init__(self):
        self._resources = ExitStack()
        self._relays = {}
        self._workers = {}

    def __enter__(self):
        try:
            self._directory = Path(self._resources.enter_context(TemporaryDirectory(prefix='liuan-meet-')))
            for name in ('timing', 'awards'):
                relay = _Relay()
                self._relays[name] = relay
                self._resources.callback(relay.close)
            for name in ('timing', 'awards'):
                self._resources.callback(self.stop, name)
                self.start(name)
        except BaseException:
            self._resources.close()
            raise
        return self

    def __exit__(self, *exc):
        return self._resources.__exit__(*exc)

    def url(self, desk):
        return self._relays[desk].url

    def start(self, desk):
        if desk in self._workers:
            raise RuntimeError(f'{desk} is already running')
        db = self._directory / f'{desk}.sqlite3'
        if desk == 'timing':
            server = serve_timing(db, 0, self.url('awards'))
        else:
            server = serve_awards(db, 0, self.url('timing'))
        worker = _Worker(server)
        self._workers[desk] = worker
        self._relays[desk].attach(worker.address)

    def stop(self, desk):
        self._relays[desk].attach(None)
        worker = self._workers.pop(desk, None)
        if worker is not None:
            worker.close()

    def reopen(self, desk):
        self.stop(desk)
        self.start(desk)

    def post(self, desk, path, payload):
        return post_json(self.url(desk), path, payload, timeout=8)

    def drop_next_success(self, desk, path):
        self._relays[desk].drop_next_success(path)

    def hold_next(self, desk, path):
        return self._relays[desk].hold_next(path)


class HTTPFlowTest(unittest.TestCase):
    def setUp(self):
        self.meet = self.enterContext(LocalMeet())

    def _check(self, desk, path, status, payload):
        observed_status, observed = self.meet.post(desk, path, payload)
        self.assertEqual(observed_status, status, (path, payload, observed))
        return observed

    def timing(self, path, status=200, **payload):
        return self._check('timing', path, status, payload)

    def awards(self, path, status=200, **payload):
        return self._check('awards', path, status, payload)
