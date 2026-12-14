from ayon_server.settings import (
    BaseSettingsModel,
    SettingsField,
)


class CustomFFmpegArgumentsModel(BaseSettingsModel):
    ffmpeg: list[str] = SettingsField(
        default_factory=list,
        title="ffmpeg"
    )
    ffprobe: list[str] = SettingsField(
        default_factory=list,
        title="ffprobe"
    )


def _ffmpeg_windows_enum():
    return [
        {
            "value": "download",
            "label": "Download from AYON server (FFmpeg 7.1)",
        },
        {"value": "winget", "label": "Install with WinGet (FFmpeg 7.1)"},
        {"value": "custom_root", "label": "Custom folder"},
        {"value": "custom_args", "label": "Custom command"},
    ]


def _ffmpeg_linux_enum():
    return [
        {
            "value": "download",
            "label": "Download from AYON server (FFmpeg 7.1)",
        },
        {"value": "custom_root", "label": "Custom folder"},
        {"value": "custom_args", "label": "Custom command"},
    ]


def _ffmpeg_macos_enum():
    return [
        {
            "value": "download",
            "label": "Download from AYON server (FFmpeg 7.1)",
        },
        {"value": "homebrew", "label": "Homebrew (must already be installed)"},
        {"value": "custom_root", "label": "Custom folder"},
        {"value": "custom_args", "label": "Custom command"},
    ]


CUSTOM_ROOT_DESCRIPTION = (
    "Folder that contains the ffmpeg and ffprobe executables."
    " Environment variables can be used as {VARIABLE}."
)
CUSTOM_ARGS_DESCRIPTION = (
    "Full command that starts each tool, one argument per row,"
    " e.g. 'rez-env', 'ffmpeg', '--', 'ffmpeg'."
    " Use it when the tools have to be started through a wrapper."
)


class FFmpegWindowsModel(BaseSettingsModel):
    _layout = "compact"
    receive_type: str = SettingsField(
        title="Source",
        enum_resolver=_ffmpeg_windows_enum,
        default="download",
        conditionalEnum=True,
    )
    custom_root: str = SettingsField(
        default_factory=str,
        title="Custom folder",
        placeholder="C:/tools/ffmpeg/bin",
        description=CUSTOM_ROOT_DESCRIPTION,
    )
    custom_args: CustomFFmpegArgumentsModel = SettingsField(
        default_factory=CustomFFmpegArgumentsModel,
        title="Custom command",
        description=CUSTOM_ARGS_DESCRIPTION,
    )


class FFmpegLinuxModel(BaseSettingsModel):
    _layout = "compact"
    receive_type: str = SettingsField(
        title="Source",
        enum_resolver=_ffmpeg_linux_enum,
        default="download",
        conditionalEnum=True,
    )
    custom_root: str = SettingsField(
        default_factory=str,
        title="Custom folder",
        placeholder="/opt/ffmpeg/bin",
        description=CUSTOM_ROOT_DESCRIPTION,
    )
    custom_args: CustomFFmpegArgumentsModel = SettingsField(
        default_factory=CustomFFmpegArgumentsModel,
        title="Custom command",
        description=CUSTOM_ARGS_DESCRIPTION,
    )


class FFmpegMacOsModel(BaseSettingsModel):
    _layout = "compact"
    receive_type: str = SettingsField(
        title="Source",
        enum_resolver=_ffmpeg_macos_enum,
        default="download",
        conditionalEnum=True,
        description=(
            "Source of ffmpeg for artist machines."
            " Homebrew option can only use installed ffmpeg version,"
            " it will not install or update ffmpeg."
        )
    )
    custom_root: str = SettingsField(
        "",
        title="Custom folder",
        placeholder="/opt/ffmpeg/bin",
        description=CUSTOM_ROOT_DESCRIPTION,
    )
    custom_args: CustomFFmpegArgumentsModel = SettingsField(
        default_factory=CustomFFmpegArgumentsModel,
        title="Custom command",
        description=CUSTOM_ARGS_DESCRIPTION,
    )


class FFmpegSettings(BaseSettingsModel):
    """Sources are tried top to bottom; the first one that works is used.

    If none works on a machine, AYON looks for ffmpeg in
    `AYON_FFMPEG_PATHS` and on `PATH`.
    """

    windows: list[FFmpegWindowsModel] = SettingsField(
        default_factory=list,
        title="Windows",
    )
    linux: list[FFmpegLinuxModel] = SettingsField(
        default_factory=list,
        title="Linux",
    )
    darwin: list[FFmpegMacOsModel] = SettingsField(
        default_factory=list,
        title="macOS",
    )
