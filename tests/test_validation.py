import logging
import sys

from ayon_third_party import utils


def _warnings(caplog):
    return [
        record.getMessage()
        for record in caplog.records
        if record.levelno == logging.WARNING
    ]


def test_valid_tool_does_not_warn(caplog):
    caplog.set_level(logging.WARNING)
    assert utils.validate_ffmpeg_args([sys.executable, "-c", "pass"])
    assert _warnings(caplog) == []


def test_missing_tool_logs_reason(caplog, tmp_path):
    caplog.set_level(logging.WARNING)
    tool_path = str(tmp_path / "ffprobe")

    assert not utils.validate_ffmpeg_args([tool_path])

    warnings = _warnings(caplog)
    assert len(warnings) == 1
    assert "Failed to run" in warnings[0]
    assert repr(tool_path) in warnings[0]


def test_failing_tool_logs_return_code_and_output(caplog):
    caplog.set_level(logging.WARNING)
    code = (
        "import sys;"
        "print('help text');"
        "sys.stderr.write('\\n'.join(f'line {i}' for i in range(10)));"
        "sys.exit(3)"
    )

    assert not utils.validate_oiio_args([sys.executable, "-c", code])

    warnings = _warnings(caplog)
    assert len(warnings) == 1
    header, output = warnings[0].split("\n", 1)
    assert "'--help'" in header
    assert "return code 3" in header
    assert output.splitlines() == [f"line {i}" for i in range(5, 10)]
