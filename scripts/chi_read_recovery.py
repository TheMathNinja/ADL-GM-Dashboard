"""One retry budget per CHI refresh, shared by rollover and verification."""
import time
from urllib.error import HTTPError, URLError
from http.client import IncompleteRead


def guarded(request):
    delays = iter((15, 45, 60))
    deadline = time.monotonic() + 190

    def send(endpoint, query='', value=None):
        if value is not None:
            return request(endpoint, query, value)
        while True:
            try:
                return request(endpoint, query)
            except (URLError, TimeoutError, ConnectionError, IncompleteRead) as exc:
                if isinstance(exc, HTTPError):
                    if exc.code not in (408, 500, 502, 503, 504) or exc.headers.get('Retry-After') is not None:
                        raise
                    exc.close()
                delay = next(delays, None)
                if delay is None or time.monotonic() + delay + 25 > deadline:
                    raise
                print(f'CHI snapshot read unavailable. Retrying in {delay}s.', flush=True)
                time.sleep(delay)
    return send
