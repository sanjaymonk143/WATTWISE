"""Local development server runner for WattWise."""

import os
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent


def ensure_local_postgres_running() -> None:
    """If the project's local PostgreSQL cluster exists and is stopped, start it."""
    pg_data = ROOT_DIR / ".pgdata"
    pg_ctl = Path("/Library/PostgreSQL/18/bin/pg_ctl")
    pg_isready = Path("/Library/PostgreSQL/18/bin/pg_isready")
    pg_run = ROOT_DIR / ".pgdata_run"

    if not (pg_data.exists() and pg_ctl.exists() and pg_isready.exists()):
        return

    probe = subprocess.run(
        [str(pg_isready), "-h", "127.0.0.1", "-p", "5433"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if probe.returncode != 0:
        pg_run.mkdir(exist_ok=True)
        subprocess.run(
            [
                str(pg_ctl),
                "-D",
                str(pg_data),
                "-l",
                str(pg_data / "postgres.log"),
                "-o",
                f"-k {pg_run} -p 5433",
                "start",
            ],
            check=False,
        )


ensure_local_postgres_running()

from app import create_app  # noqa: E402

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    debug = os.environ.get("FLASK_DEBUG", "1") in ("1", "true", "True")
    app.run(host="127.0.0.1", port=port, debug=debug)
