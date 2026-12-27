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
                minimum = 0
                if isinstance(exc, HTTPError):
                    if exc.code not in (408, 500, 502, 503, 504):
                        raise
                    wait = exc.headers.get('Retry-After')
                    if wait is not None:
                        if (exc.code != 503 or query != '&targets=all' or not wait.isascii()
                                or not wait.isdecimal() or len(wait) > 2 or int(wait) > 60):
                            raise
                        minimum = int(wait)
                    exc.close()
                delay = next(delays, None)
                if delay is None:
                    raise
                delay = max(delay, minimum)
                if time.monotonic() + delay + 25 > deadline:
                    raise
                print(f'CHI snapshot read unavailable. Retrying in {delay}s.', flush=True)
                time.sleep(delay)
    return send


def allow_readback(error):
    """Respect bounded server cooldowns before checking a single PUT's outcome."""
    if error.code not in (400, 409, 408, 500, 502, 503, 504):
        return False
    delay = error.headers.get('Retry-After')
    if delay is None:
        return True
    if (error.code != 503 or not delay.isascii() or not delay.isdecimal()
            or len(delay) > 2 or int(delay) > 60):
        return False
    error.close()
    print('CHI publication uncertain. Waiting for read-only verification.')
    time.sleep(int(delay))
    return True


def verified_snapshot(request, endpoint, targets, generated, deadline, initial=None):
    """Reconcile both shared views without repeating a possibly committed PUT."""
    from chi_injury_report import verify_shared
    for delay in (0, 10, 30):
        if delay:
            print(f'CHI shared views unverified. Reading both again in {delay}s.')
            time.sleep(delay)
        shared = initial if not delay and initial is not None else request(endpoint, '&view=shared').get('snapshot')
        feed = request('play-probabilities', f"&week={targets['week']}&view=shared")
        try:
            verify_shared(targets, shared, feed, generated)
            return shared
        except RuntimeError as error:
            if (str(error) != 'Shared publication is stale or inconsistent'
                    or delay == 30 or time.monotonic() + (30 if delay else 10) + 50 > deadline):
                raise
