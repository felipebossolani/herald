"""Top-level command line behavior."""

from importlib.metadata import version

import pytest

from herald.cli import main


@pytest.mark.parametrize("argv", [["--version"], ["--config", "/app/config.json", "--version"]])
def test_Should_PrintPackageVersion_When_VersionFlagGiven(argv, capsys):
    with pytest.raises(SystemExit) as exit_:
        main(argv)
    assert exit_.value.code == 0
    assert capsys.readouterr().out == f"herald {version('herald')}\n"
