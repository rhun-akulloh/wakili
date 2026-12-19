"""Database helpers for long-lived requests such as live streams."""

from asgiref.sync import sync_to_async
from django.conf import settings
from django.db import connection


def _pooled():
    return bool(settings.DATABASES["default"].get("OPTIONS", {}).get("pool"))


def stream_query(func):
    """Run a short database read for a live stream, then hand the connection back.

    A live stream stays open for minutes. Without this, each open stream keeps its own
    database connection the whole time, so a few dozen people online use up the
    database's connection limit. With pooling on (Postgres), the read runs on the shared
    worker threads and the connection goes back to the pool straight away, so many
    streams share a few connections. Without pooling (SQLite in development and tests)
    it runs as before, on the request's own thread.
    """

    def run(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        finally:
            connection.close()  # returns it to the pool

    pooled_call = sync_to_async(run, thread_sensitive=False)
    plain_call = sync_to_async(func)

    async def call(*args, **kwargs):
        return await (pooled_call if _pooled() else plain_call)(*args, **kwargs)

    return call
