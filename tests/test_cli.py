import pytest

from taxi_data_agent.cli import main


@pytest.mark.parametrize("passed,exit_code", [(1, 0), (0, 1)])
def test_evaluation_failures_fail_the_command(monkeypatch, capsys, passed, exit_code):
    monkeypatch.setattr("sys.argv", ["taxi-data-agent", "--suite", "demo", "evaluate"])
    monkeypatch.setattr(
        "taxi_data_agent.evaluation.evaluate_agent",
        lambda *args, **kwargs: {"passed": passed, "total": 1},
    )
    if exit_code:
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == exit_code
    else:
        main()
    assert '"total": 1' in capsys.readouterr().out
