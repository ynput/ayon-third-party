from ayon_server.settings import (
    BaseSettingsModel,
    SettingsField,
)


class CustomOIIOArgumentsModel(BaseSettingsModel):
    oiiotool: list[str] = SettingsField(
        default_factory=list,
        title="oiiotool (required)"
    )
    maketx: list[str] = SettingsField(
        default_factory=list,
        title="maketx (required)"
    )
    iv: list[str] = SettingsField(
        default_factory=list,
        title="iv (optional)"
    )
    iinfo: list[str] = SettingsField(
        default_factory=list,
        title="iinfo (optional)"
    )
    igrep: list[str] = SettingsField(
        default_factory=list,
        title="igrep (optional)"
    )
    idiff: list[str] = SettingsField(
        default_factory=list,
        title="idiff (optional)"
    )
    iconvert: list[str] = SettingsField(
        default_factory=list,
        title="iconvert (optional)"
    )


def _openimageio_windows_enum():
    return [
        {
            "value": "download",
            "label": "Download from AYON server (OpenImageIO 3.0.6)",
        },
        {"value": "custom_root", "label": "Custom folder"},
        {"value": "custom_args", "label": "Custom command"},
    ]


def _openimageio_linux_enum():
    return [
        {
            "value": "download",
            "label": "Download from AYON server (OpenImageIO 3.0.6)",
        },
        {"value": "custom_root", "label": "Custom folder"},
        {"value": "custom_args", "label": "Custom command"},
    ]


def _openimageio_macos_enum():
    return [
        {"value": "homebrew", "label": "Homebrew (must already be installed)"},
        {"value": "custom_root", "label": "Custom folder"},
        {"value": "custom_args", "label": "Custom command"},
    ]


CUSTOM_ROOT_DESCRIPTION = (
    "Folder that contains the OpenImageIO executables (oiiotool, maketx...)."
    " Environment variables can be used as {VARIABLE}."
)
CUSTOM_ARGS_DESCRIPTION = (
    "Full command that starts each tool, one argument per row,"
    " e.g. 'rez-env', 'openimageio', '--', 'oiiotool'."
    " Use it when the tools have to be started through a wrapper."
)


class OIIOWindowsModel(BaseSettingsModel):
    _layout = "compact"
    receive_type: str = SettingsField(
        title="Source",
        enum_resolver=_openimageio_windows_enum,
        default="download",
        conditionalEnum=True,
    )
    custom_root: str = SettingsField(
        default_factory=str,
        title="Custom folder",
        placeholder="C:/tools/oiio/bin",
        description=CUSTOM_ROOT_DESCRIPTION,
    )
    custom_args: CustomOIIOArgumentsModel = SettingsField(
        default_factory=CustomOIIOArgumentsModel,
        title="Custom command",
        description=CUSTOM_ARGS_DESCRIPTION,
    )


class OIIOLinuxModel(BaseSettingsModel):
    _layout = "compact"
    receive_type: str = SettingsField(
        title="Source",
        enum_resolver=_openimageio_linux_enum,
        default="download",
        conditionalEnum=True,
    )
    custom_root: str = SettingsField(
        default_factory=str,
        title="Custom folder",
        placeholder="/opt/oiio/bin",
        description=CUSTOM_ROOT_DESCRIPTION,
    )
    custom_args: CustomOIIOArgumentsModel = SettingsField(
        default_factory=CustomOIIOArgumentsModel,
        title="Custom command",
        description=CUSTOM_ARGS_DESCRIPTION,
    )


class OIIOMacOsModel(BaseSettingsModel):
    _layout = "compact"
    receive_type: str = SettingsField(
        title="Source",
        enum_resolver=_openimageio_macos_enum,
        default="homebrew",
        conditionalEnum=True,
        description=(
            "Source of openimageio for artist machines."
            " Homebrew option can only use installed openimageio version,"
            " it will not install or update openimageio."
        )
    )
    custom_root: str = SettingsField(
        "",
        title="Custom folder",
        placeholder="/opt/oiio/bin",
        description=CUSTOM_ROOT_DESCRIPTION,
    )
    custom_args: CustomOIIOArgumentsModel = SettingsField(
        default_factory=CustomOIIOArgumentsModel,
        title="Custom command",
        description=CUSTOM_ARGS_DESCRIPTION,
    )


class OIIOSettings(BaseSettingsModel):
    """Sources are tried top to bottom; the first one that works is used.

    If none works on a machine, AYON looks for OpenImageIO tools in
    `AYON_OIIO_PATHS` and on `PATH`.
    """

    windows: list[OIIOWindowsModel] = SettingsField(
        default_factory=list,
        title="Windows",
    )
    linux: list[OIIOLinuxModel] = SettingsField(
        default_factory=list,
        title="Linux",
    )
    darwin: list[OIIOMacOsModel] = SettingsField(
        default_factory=list,
        title="macOS",
    )
