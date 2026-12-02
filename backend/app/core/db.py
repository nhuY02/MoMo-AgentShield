"""Connection pool. Every transaction steps down to the least-privilege runtime role."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

Connection = psycopg.Connection[dict[str, Any]]


class Database:
    def __init__(self, url: str, pool_size: int = 8, connect_timeout: int = 3) -> None:
        self._pool = ConnectionPool(
            url,
            min_size=0,
            max_size=pool_size,
            max_idle=120,
            open=False,
            check=ConnectionPool.check_connection,
            kwargs={"row_factory": dict_row, "connect_timeout": connect_timeout},
        )

    def open(self) -> None:
        self._pool.open()

    def close(self) -> None:
        self._pool.close()

    @contextmanager
    def transaction(self) -> Iterator[Connection]:
        with self._pool.connection(timeout=10) as conn, conn.transaction():
            # SET LOCAL keeps working behind transaction-pooling proxies.
            conn.execute("SET LOCAL ROLE agentshield_runtime")
            yield conn
