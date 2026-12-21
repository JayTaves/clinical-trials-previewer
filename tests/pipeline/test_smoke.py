import subprocess
import sys


def test_cli_lists_subcommands():
    result = subprocess.run(
        [sys.executable, "-m", "pipeline", "--help"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    for name in ("fetch", "enrich", "build", "review"):
        assert name in result.stdout
