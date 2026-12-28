"""Serialize workflows sharing one local runtime on macOS/Linux."""
from contextlib import contextmanager
from functools import wraps
import fcntl


def serialized(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with (self.store.runtime / 'workflow.lock').open('a') as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                return method(self, *args, **kwargs)
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    return wrapped
