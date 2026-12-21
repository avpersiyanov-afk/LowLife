"""Consistent backups and serialised catalog writes."""

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import os
import sqlite3
import subprocess
import threading
import sqlalchemy as sa
from .database import migrate

lock = threading.RLock()


def backup(engine, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    name = folder / datetime.now(timezone.utc).strftime("engineering-%Y%m%d-%H%M%S-%f")
    tmp = name.with_suffix(".partial")
    if engine.dialect.name == "sqlite":
        target = name.with_suffix(".sqlite")
        with engine.connect() as src:
            dst = sqlite3.connect(tmp)
            try:
                src.connection.driver_connection.backup(dst)
                if dst.execute("pragma integrity_check").fetchone()[0] != "ok":
                    raise ValueError("backup")
            finally:
                dst.close()
    else:
        target = name.with_suffix(".dump")
        u = engine.url
        env = dict(os.environ, PGPASSWORD=u.password or os.getenv("PGPASSWORD", ""))
        subprocess.run(
            [
                "pg_dump",
                "-Fc",
                "-h",
                u.host or "localhost",
                "-p",
                str(u.port or 5432),
                "-U",
                u.username,
                "-f",
                str(tmp),
                u.database,
            ],
            env=env,
            check=True,
        )
        subprocess.run(
            ["pg_restore", "-l", str(tmp)], stdout=subprocess.DEVNULL, check=True
        )
    tmp.replace(target)
    return target.name


def initialize(engine, folder):
    if sa.inspect(engine).has_table("alembic_version"):
        with engine.connect() as db:
            if db.scalar(sa.text("select version_num from alembic_version")) == "004":
                return
        backup(engine, folder)
    elif sa.inspect(engine).get_table_names():
        raise ValueError("Expected an empty database")
    migrate(engine)


@contextmanager
def write(engine, folder, archive=False):
    with lock:
        if archive:
            backup(engine, folder)
        with engine.begin() as db:
            if engine.dialect.name == "postgresql":
                db.execute(sa.text("select pg_advisory_xact_lock(8765001)"))
            else:
                db.exec_driver_sql("BEGIN IMMEDIATE")
            yield db
