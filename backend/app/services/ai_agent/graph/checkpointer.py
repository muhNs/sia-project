from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver


@contextmanager
def open_sqlite_checkpointer(path: str | Path) -> Iterator[SqliteSaver]:
    database = Path(path)
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database, check_same_thread=False)) as connection:
        yield SqliteSaver(
            connection,
            serde=JsonPlusSerializer(allowed_msgpack_modules=[]),
        )
