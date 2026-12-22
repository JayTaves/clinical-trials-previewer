import subprocess
import sys
from pathlib import Path

from pipeline.__main__ import COMMANDS

ROOT = Path(__file__).resolve().parents[2]


def test_cli_lists_subcommands():
    result = subprocess.run([sys.executable, "-m", "pipeline", "--help"], capture_output=True, text=True, cwd=ROOT)
    assert result.returncode == 0, result.stderr
    for name in COMMANDS:
        assert name in result.stdout
