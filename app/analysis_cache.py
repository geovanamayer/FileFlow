"""Short-lived parsed tables. Only the originating login can query a table."""
from secrets import token_urlsafe
from sys import getsizeof
from threading import Lock, Timer
from time import monotonic

TTL = 600
LIMIT = 128 * 1024**2
_tables = {}
_lock = Lock()


def discard(key):
    with _lock:
        item = _tables.pop(key, None)
        if item:
            item[-1].cancel()


def remember(session, headers, rows):
    size = getsizeof(rows)
    for row in (headers, *rows):
        size += getsizeof(row) + sum(map(getsizeof, row))
        if size > LIMIT:
            return None
    key = (session, token_urlsafe(24))
    timer = Timer(TTL, discard, args=(key,))
    timer.daemon = True
    with _lock:
        while _tables and (len(_tables) >= 32 or sum(v[0] for v in _tables.values()) + size > LIMIT):
            _tables.pop(next(iter(_tables)))[-1].cancel()
        _tables[key] = (size, monotonic() + TTL, headers, rows, timer)
        timer.start()
    return key[1]


def lookup(session, token):
    with _lock:
        item = _tables.get((session, token))
        if item and monotonic() < item[1]:
            return item[2:4]


def forget(session):
    with _lock:
        for key in list(_tables):
            if key[0] == session:
                _tables.pop(key)[-1].cancel()
