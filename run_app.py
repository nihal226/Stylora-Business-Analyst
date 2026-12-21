
"""Launch the STYLORA IQ dashboard and synchronization scheduler."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import socket
import time
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent


def build_environment() -> dict[str, str]:
    """Prepare the environment for both child processes."""

    env = os.environ.copy()

    backend_path = str(PROJECT_ROOT / "backend" / "src")
    existing_path = env.get("PYTHONPATH")

    env["PYTHONPATH"] = (
        backend_path + os.pathsep + existing_path
        if existing_path
        else backend_path
    )

    return env


def stop_process(process: subprocess.Popen | None) -> None:
    """Request graceful shutdown before forcing termination."""

    if process is None or process.poll() is not None:
        return

    try:
        if os.name == "nt":
            process.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            process.send_signal(signal.SIGINT)

        process.wait(timeout=60)

    except (subprocess.TimeoutExpired, OSError):
        process.terminate()

        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()

def is_port_available(
    host: str = "127.0.0.1",
    port: int = 8501,
) -> bool:
    """Check whether the dashboard port is available."""

    with socket.socket(
        socket.AF_INET,
        socket.SOCK_STREAM,
    ) as sock:
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False
def main() -> int:
    if not is_port_available():
        print(
            "Port 8501 is already in use. "
            "STYLORA IQ may already be running."
        )
        return 1
    env = build_environment()

    scheduler = None
    dashboard = None
    scheduler_exit_reported = False

    process_options = {
        "cwd": PROJECT_ROOT,
        "env": env,
    }

    if os.name == "nt":
        process_options["creationflags"] = (
            subprocess.CREATE_NEW_PROCESS_GROUP
        )

    print("=" * 55)
    print("STYLORA IQ - Business Intelligence Dashboard")
    print("=" * 55)

    try:
        print("Starting multi branch synchronization scheduler...")

        scheduler = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "stylora_iq.sync_cli",
                "daemon",
            ],
            **process_options,
        )

        print("Starting Streamlit dashboard...")

        dashboard = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                "dashboard/app.py",
                "--server.address",
                "127.0.0.1",
                "--server.port",
                "8501",
            ],
            **process_options,
        )

        print("Dashboard URL: http://localhost:8501")
        print("Press Ctrl+C to stop STYLORA IQ.")

        while dashboard.poll() is None:

            if (
                scheduler.poll() is not None
                and not scheduler_exit_reported
            ):
                print(
                    "Synchronization scheduler stopped. "
                    "The dashboard remains available."
                )
                scheduler_exit_reported = True

            time.sleep(1)

        return dashboard.returncode or 0

    except KeyboardInterrupt:
        print("\nStopping STYLORA IQ...")
        return 0

    finally:
        stop_process(dashboard)
        stop_process(scheduler)
        print("STYLORA IQ stopped.")


if __name__ == "__main__":
    raise SystemExit(main())
