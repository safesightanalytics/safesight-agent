from pathlib import Path

from safesight_agent.cli import main


def test_cli_tasks_lists_15_free_sample_tasks(capsys):
    rc = main(["tasks", "--limit", "50"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Tasks in" in out
    assert ": 15" in out
