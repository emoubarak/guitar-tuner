"""The command's verbs in a throwaway HOME: python3 tests/test_verbs.py"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

COMMAND = str(Path(__file__).resolve().parents[1] / "guitar-tuner")

with tempfile.TemporaryDirectory() as home:
    def run(*args):
        env = {"HOME": home, "PATH": os.environ["PATH"]}
        return subprocess.run([sys.executable, COMMAND, *args], capture_output=True, text=True, env=env)

    entry = Path(home, ".local/share/applications/io.github.emoubarak.GuitarTuner.desktop")
    assert run("install").returncode == 0 and entry.exists()
    assert json.loads(run("status", "--json").stdout)["units"] == []
    assert json.loads(run("doctor", "--json").stdout)
    assert run("uninstall").returncode == 0 and not entry.exists()
print("ok")
