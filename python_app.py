"""Entrypoint wrapper so the app can be started via `python python_app.py`."""

from app import run_server

if __name__ == "__main__":
    run_server()
