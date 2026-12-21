import os
import sys
import logging
from pathlib import Path
import uvicorn
from apps.engineering.api import create
from apps.engineering.database import connect
from apps.engineering.storage import backup


def main():
    demo = "--demo" in sys.argv
    root = (
        Path(os.environ["LOCALAPPDATA"]) / "LowLife" / "EngineeringDemo"
        if demo
        else Path(os.environ["LL_HOME"])
    )
    root.mkdir(exist_ok=True, parents=True)
    logging.basicConfig(filename=root / "server.log", level=logging.INFO)
    engine = connect(
        "sqlite:///" + str(root / "demo.sqlite") if demo else os.environ["LL_DATABASE"]
    )
    folder = (
        root / "backups"
        if demo
        else Path(os.environ.get("LL_BACKUPS", root / "backups"))
    )
    if "--backup" in sys.argv:
        print(backup(engine, folder))
        return
    port = int(os.environ.get("LL_DEMO_PORT", "8765")) if demo else 18765
    app = create(engine, folder, os.getenv("LL_GATEWAY", ""), demo, port)
    if demo:
        from apps.engineering.demo import seed

        seed(engine)
    if "--self-test" in sys.argv:
        from apps.engineering.publication import candidate

        with engine.connect() as db:
            print("Validated rows:", len(candidate(db)))
        return
    if not demo:
        from threading import Thread
        import time

        def daily():
            while True:
                try:
                    logging.info("Daily backup %s", backup(engine, folder))
                    time.sleep(86400)
                except Exception:
                    logging.exception("Backup failed")
                    time.sleep(3600)

        Thread(target=daily, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=port, proxy_headers=False)


if __name__ == "__main__":
    main()
