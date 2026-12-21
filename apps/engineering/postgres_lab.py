"""Isolated Windows integration test. Only a temporary cluster on loopback is used."""

import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time

from fastapi.testclient import TestClient
import sqlalchemy as sa
from apps.engineering.api import create
from apps.engineering.database import connect, integrity
from apps.engineering.demo import seed
from apps.engineering.storage import backup
from apps.engineering.publication import snapshot
from lowlife.documentation_history import digest


@contextmanager
def cluster(root, bin_dir):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    password = secrets.token_urlsafe(32)
    key = root / "one-use"
    key.write_text(password + "\n", encoding="ascii")
    data = root / "cluster"
    os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ["PATH"]
    env = dict(
        os.environ, PGPASSWORD=password, PGHOST="127.0.0.1", PGPORT=port, PGUSER="lab"
    )

    def pg(command, *args):
        return subprocess.run(
            [bin_dir / (command + ".exe"), *args],
            check=True,
            env=env,
            creationflags=subprocess.CREATE_NO_WINDOW,
            stdout=subprocess.DEVNULL,
        )

    pg(
        "initdb",
        "-D",
        data,
        "-U",
        "lab",
        "-A",
        "scram-sha-256",
        "--pwfile",
        key,
        "--locale=C",
        "-E",
        "UTF8",
    )
    key.unlink()
    pg(
        "pg_ctl",
        "-D",
        data,
        "-l",
        root / "postgres.log",
        "-o",
        "-h 127.0.0.1 -p " + port,
        "-w",
        "start",
    )
    try:
        pg("createdb", "catalog")
        pg("createdb", "restored")
        yield (
            pg,
            sa.URL.create(
                "postgresql+psycopg",
                username="lab",
                password=password,
                host="127.0.0.1",
                port=int(port),
                database="catalog",
            ),
        )
    finally:
        pg("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")


def populate(db):
    # Synthetic bulk fixtures, bypassing HTTP intentionally. Runtime changes use /changes.
    common = "id,code,name,status,active,version,created,modified,author,editor"
    for table, n, extra, values in [
        (
            "revit_family_types",
            10000,
            "family",
            "(select id from revit_families where purpose='model' limit 1)",
        ),
        (
            "model_family_bindings",
            10000,
            "model,symbol,unique_id",
            "(select id from project_models limit 1),md5('revit_family_types'||i)::uuid::text,i::text",
        ),
        (
            "equipment_schematic_mappings",
            50000,
            "system,model_type,node,preferred,allowed,priority",
            "(select id from systems where code='СКУД'),md5('revit_family_types'||(1+(i-1)%10000))::uuid::text,(select id from revit_family_types where code='schematic'),true,true,(i-1)/10000",
        ),
        (
            "instances",
            100000,
            "binding,unique_id",
            "md5('model_family_bindings'||(1+(i-1)%10000))::uuid::text,i::text",
        ),
    ]:
        db.execute(
            sa.text(f"""insert into {table} ({common},{extra})
            select md5('{table}'||i)::uuid::text,'LAB-'||i,'Lab '||i,'approved',true,1,
            now()::text,now()::text,'lab','lab',{values} from generate_series(1,{n}) as i""")
        )
    integrity(db)


def exercise(root, pg, url, large):
    engine = connect(url)
    secret = secrets.token_hex(32)
    app = create(engine, root, secret)
    seed(engine)
    p = "/api/v1/"

    def headers(n):
        return {
            "X-Gateway": secret,
            "X-Role": "admin",
            "X-Principal": base64.b64encode(("lab/" + str(n)).encode()).decode(),
            "X-LowLife": "1",
        }

    with TestClient(app, headers=headers(0)) as client:

        def publish():
            token = client.get(p + "compare").raise_for_status().json()["digest"]
            number = (
                client.post(p + "publish?expected=" + token, json={})
                .raise_for_status()
                .json()
            )
            return number, token

        assert publish()[0] == 1
        project = client.get(p + "rows/projects").json()["rows"][0]["id"]
        assert client.get(p + "overview").is_success
        assert client.get(p + "sync", params={"project": project}).json()["number"] == 1

        def edit(n):
            return client.post(
                p + "changes",
                headers=headers(n),
                json=[
                    dict(
                        entity="projects",
                        id=project,
                        version=1,
                        data=dict(description="revision " + str(n)),
                    )
                ],
            ).status_code

        with ThreadPoolExecutor(4) as pool:
            outcomes = sorted(pool.map(edit, range(4)))
            assert outcomes == [200, 409, 409, 409], outcomes
        print("Concurrency", outcomes, flush=True)
        if large:
            t = time.perf_counter()
            with engine.begin() as db:
                populate(db)
            print("Load seconds", round(time.perf_counter() - t, 2), flush=True)

            def read(n):
                for i in range(10):
                    r = (
                        client.get(
                            p + "rows/instances",
                            headers=headers(n),
                            params={"offset": (i * 4 + n) * 100},
                        )
                        .raise_for_status()
                        .json()
                    )
                    assert len(r["rows"]) == 100 and r["total"] == 100000

            t = time.perf_counter()
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(read, range(4)))
            print(
                "40 concurrent paginated requests seconds",
                round(time.perf_counter() - t, 2),
                flush=True,
            )
        t = time.perf_counter()
        release, token = publish()
        print(
            "Comparison and publication seconds",
            round(time.perf_counter() - t, 2),
            flush=True,
        )
        assert client.post(
            p + "pin", params=dict(project=project, number=release, expected=1), json={}
        ).is_success
    dump = root / backup(engine, root)
    engine.dispose()
    pg(
        "pg_restore",
        "--exit-on-error",
        "--single-transaction",
        "--no-owner",
        "-d",
        "restored",
        dump,
    )
    restored = connect(url.set(database="restored"))
    with restored.connect() as db:
        data = snapshot(db, release)
        assert digest(data) == token
        assert db.scalar(sa.text("select release_id from pins")) == release
        print(
            "Recovered",
            len(data),
            "rows, SHA-256 OK, database bytes",
            db.scalar(sa.text("select pg_database_size(current_database())")),
        )
    restored.dispose()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="LowLife-PG-") as name:
        root = Path(name)
        with cluster(root, Path(sys.argv[1]).resolve()) as (pg, url):
            if "--exe" in sys.argv:
                exe = Path(sys.argv[sys.argv.index("--exe") + 1]).resolve()
                env = dict(
                    os.environ,
                    LL_HOME=str(root / "server"),
                    LL_DATABASE=url.render_as_string(hide_password=False),
                    LL_GATEWAY=secrets.token_urlsafe(48),
                    LL_BACKUPS=str(root / "archive"),
                )
                for flag in ("--self-test", "--backup"):
                    subprocess.run(
                        [exe, flag],
                        env=env,
                        check=True,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                    )
                assert len(list((root / "archive").glob("*.dump"))) == 1
            exercise(root, pg, url, "--large" in sys.argv)
