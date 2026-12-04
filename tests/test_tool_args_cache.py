"""Tests for caching of downloaded ffmpeg and OIIO tool arguments.

Requires 'client' and ayon-core's 'client' folder on PYTHONPATH.
"""
from __future__ import annotations

import os

import pytest

from ayon_third_party import utils

FFMPEG_ROOT = os.path.join("downloaded", "ffmpeg")
OIIO_ROOT = os.path.join("downloaded", "oiio")


@pytest.fixture
def validate_calls(monkeypatch):
    calls = []

    def _validate(args):
        calls.append(args)
        return True

    monkeypatch.setattr(utils.platform, "system", lambda: "Windows")
    monkeypatch.setattr(
        utils,
        "get_addon_settings",
        lambda: {
            "ffmpeg": {"use_downloaded": True},
            "oiio": {"use_downloaded": True},
        },
    )
    monkeypatch.setattr(
        utils, "is_ffmpeg_download_needed", lambda *_: False
    )
    monkeypatch.setattr(utils, "is_oiio_download_needed", lambda *_: False)
    monkeypatch.setattr(
        utils, "get_downloaded_ffmpeg_root", lambda *_: FFMPEG_ROOT
    )
    monkeypatch.setattr(
        utils, "get_downloaded_oiio_root", lambda *_: OIIO_ROOT
    )
    monkeypatch.setattr(utils, "validate_ffmpeg_args", _validate)
    monkeypatch.setattr(utils, "validate_oiio_args", _validate)
    monkeypatch.setattr(
        utils._FFmpegArgs,
        "tools",
        dict.fromkeys(utils._FFmpegArgs.tools, utils.NOT_SET),
    )
    monkeypatch.setattr(
        utils._OIIOArgs,
        "tools",
        dict.fromkeys(utils._OIIOArgs.tools, utils.NOT_SET),
    )
    return calls


@pytest.mark.parametrize(
    "get_arguments, tool_name, root",
    [
        (utils.get_ffmpeg_arguments, "ffmpeg", FFMPEG_ROOT),
        (utils.get_ffmpeg_arguments, "ffprobe", FFMPEG_ROOT),
        (utils.get_oiio_arguments, "oiiotool", OIIO_ROOT),
        (utils.get_oiio_arguments, "maketx", OIIO_ROOT),
    ],
)
def test_windows_downloaded_tool_args_are_cached(
    validate_calls, get_arguments, tool_name, root
):
    expected = [os.path.sep.join([root, "bin", f"{tool_name}.exe"])]

    for _ in range(3):
        assert get_arguments(tool_name) == expected

    assert validate_calls == [expected]
