from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event, Lock
from unittest.mock import patch

from tests.http_fixture import LocalMeet


@contextmanager
def hold_success_reply(meet, desk, path):
    """Pause the first HTTP 200 for this path after its handler has run."""
    handler_type = meet._workers[desk].server.RequestHandlerClass
    original_send = handler_type._send_json
    reached = Event()
    release = Event()
    selection = Lock()

    def send(handler, status, body):
        with selection:
            hold = handler.path == path and status == 200 and not reached.is_set()
            if hold:
                reached.set()
        if hold:
            release.wait()
        return original_send(handler, status, body)

    with patch.object(handler_type, "_send_json", send):
        try:
            yield reached
        finally:
            release.set()


def check_reply_gate():
    payload = {"heat_id": "R", "runners": ["A"], "start_ms": 1000}
    expected = (200, payload)
    with LocalMeet() as meet, ThreadPoolExecutor(max_workers=1) as pool:
        with hold_success_reply(meet, "timing", "/open") as reached:
            pending = pool.submit(meet.post, "timing", "/open", payload)
            if not reached.wait(2) or pending.done():
                raise AssertionError("The original response was not held")
            conflict = meet.post("timing", "/open", payload | {"runners": ["B"]})
            if conflict != (409, {"error": "heat_conflict"}):
                raise AssertionError(f"Held request did not register the original roster: {conflict}")
            if meet.post("timing", "/open", payload) != expected:
                raise AssertionError("The gate held a second successful response")
        if pending.result(timeout=6) != expected:
            raise AssertionError("The released response did not preserve the original roster")
    print("Reply gate checked against the saved roster R/A")


if __name__ == "__main__":
    check_reply_gate()
