import json

import pytest

from conftest import FIXTURES
from spec2backlog.cli import main
from spec2backlog.schema import Backlog


def test_cli_with_fake_responses(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            "propose",
            str(FIXTURES / "sample_prd.md"),
            "--project",
            "EXP",
            "--fake-responses",
            str(FIXTURES / "sample_fake_responses.json"),
        ]
    )
    out, err = capsys.readouterr()
    assert code == 0, err
    backlog = Backlog.model_validate(json.loads(out))
    assert [e.local_id for e in backlog.epics] == ["E1", "E2", "E3"]
    assert sum(len(e.tickets) for e in backlog.epics) == 6
    assert "pass 1: 3 epics" in err


def test_cli_reports_partial_failure(capsys: pytest.CaptureFixture[str], tmp_path) -> None:  # type: ignore[no-untyped-def]
    script = json.loads((FIXTURES / "sample_fake_responses.json").read_text())
    script = script[:2] + ["bad", "bad"] + script[3:]
    path = tmp_path / "script.json"
    path.write_text(json.dumps(script))
    code = main(["propose", str(FIXTURES / "sample_prd.md"), "--project", "EXP", "--fake-responses", str(path)])
    out, err = capsys.readouterr()
    assert code == 3
    assert "epic E2 failed (invalid_output)" in err
    Backlog.model_validate(json.loads(out))


def test_cli_missing_file(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["propose", "nope.md", "--project", "EXP", "--fake-responses", "x.json"]) == 1
    assert "error:" in capsys.readouterr().err
