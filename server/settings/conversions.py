from __future__ import annotations

from copy import deepcopy
from typing import Any

PLATFORM_NAMES = (
    "windows",
    "linux",
    "darwin",
)


def _convert_tools_settings_1_5_0(
    tool_overrides: dict[str, Any] | None,
    tool_names: list[str],
) -> None:
    if not tool_overrides:
        return

    use_downloaded = tool_overrides.pop("use_downloaded", None)
    custom_args = tool_overrides.pop("custom_args", None)
    custom_roots = tool_overrides.pop("custom_roots", None)
    if (
        use_downloaded is None
        and custom_args is None
        and custom_roots is None
    ):
        return

    for platform_name in PLATFORM_NAMES:
        if platform_name in tool_overrides:
            return

    if use_downloaded is None:
        use_downloaded = True

    # Before 1.5.0 'use_downloaded' meant download only, custom roots and
    #   custom args were ignored. Platform defaults (download, or homebrew
    #   for OIIO on macOS) are the closest match.
    if use_downloaded:
        return

    if custom_args is None:
        custom_args = {}

    if custom_roots is None:
        custom_roots = {}

    items_by_platform = {
        platform_name: []
        for platform_name in PLATFORM_NAMES
    }

    # Custom args were tried before custom roots. There is no platform
    #   specific information in custom args, so they are added for each
    #   platform.
    args_by_tool_name = {}
    max_args_length = 0
    for tool_name in tool_names:
        items = custom_args.get(tool_name) or []
        filtered_args = [
            item["args"]
            for item in items
            if item.get("args")
        ]
        args_by_tool_name[tool_name] = filtered_args
        max_args_length = max(max_args_length, len(filtered_args))

    for idx in range(max_args_length):
        item_args = {}
        for tool_name in tool_names:
            tool_args = args_by_tool_name[tool_name]
            args = []
            if idx < len(tool_args):
                args = tool_args[idx]
            item_args[tool_name] = args

        for items in items_by_platform.values():
            items.append({
                "receive_type": "custom_args",
                "custom_args": deepcopy(item_args),
            })

    for platform_name, items in items_by_platform.items():
        for root in custom_roots.get(platform_name) or []:
            if root:
                items.append({
                    "receive_type": "custom_root",
                    "custom_root": root,
                })

    # Download was disabled, so every platform is overridden, even with an
    #   empty list, to keep download off.
    tool_overrides.update(items_by_platform)


def _convert_settings_1_5_0(overrides):
    if not overrides:
        return

    _convert_tools_settings_1_5_0(
        overrides.get("ffmpeg"),
        ["ffmpeg", "ffprobe"],
    )
    _convert_tools_settings_1_5_0(
        overrides.get("oiio"),
        ["oiiotool", "maketx", "iv", "iinfo", "igrep", "idiff", "iconvert"]
    )


def convert_settings_overrides(
    source_version: str,
    overrides: dict[str, Any],
) -> dict[str, Any]:
    _convert_settings_1_5_0(overrides)
    return overrides
