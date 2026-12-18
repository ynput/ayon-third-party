#!/usr/bin/env python

"""Prepares server package from addon repo to upload to server.

Requires Python 3.9. (Or at least 3.8+).

This script should be called from cloned addon repo.

It will produce 'package' subdirectory which could be pasted into server
addon directory directly (eg. into `ayon-backend/addons`).

Format of package folder:
ADDON_REPO/package/{addon name}/{addon version}

You can specify `--output_dir` in arguments to change output directory where
package will be created. Existing package directory will always be purged if
already present! This could be used to create package directly in server folder
if available.

Package contains server side files directly,
client side code zipped in `private` subfolder.
"""

import os
import sys
import re
import io
import json
import shutil
import platform
import argparse
import logging
import collections
import zipfile
import subprocess
import hashlib
import urllib.request
from pathlib import Path
from typing import Optional, Iterable, Pattern, Union, List, Tuple

import package

DISTRIBUTE_SOURCE_URL: str = "https://distribute.ynput.io/thirdparty"
FFMPEG_SOURCES = {
    "windows": {
        "url": f"{DISTRIBUTE_SOURCE_URL}/ffmpeg-9.1-windows_x86_64.tar.xz",
        "checksum": (
            "c28f02829943376ddc8c99d0f57588f7dbb00694d5cc778263cc82de62f2f269"
        ),
        "checksum_algorithm": "sha256",
    },
    "linux": {
        "url": (
            f"{DISTRIBUTE_SOURCE_URL}/"
            "ffmpeg-9.1-linux_glibc2.28_x86_64.tar.xz"
        ),
        "checksum": (
            "82d2bc9b894afa8dfc6140ac94aa82443b50c988d2554b8f352b0efc2a68187c"
        ),
        "checksum_algorithm": "sha256",
    },
    "darwin": {
        "url": f"{DISTRIBUTE_SOURCE_URL}/ffmpeg-9.1-macos_arm64.tar.xz",
        "checksum": (
            "70af2d42682de9d247ed1f9b6506a6d36a3da9838a358ae2a3abd3d72f236897"
        ),
        "checksum_algorithm": "sha256",
    }
}
OIIO_SOURCES = {
    "windows": {
        "url": (
            f"{DISTRIBUTE_SOURCE_URL}/"
            "openimageio-v3.2.3.0-windows_x86_64.zip"
        ),
        "checksum": (
            "87594bf8654d493c0b9b1f35211ae2faad0820688db7cbc36af0503c5ea9630b"
        ),
        "checksum_algorithm": "sha256",
    },
    "linux": {
        "url": (
            f"{DISTRIBUTE_SOURCE_URL}/"
            "openimageio-v3.2.3.0-linux_glibc2.28_x86_64.tar.gz"
        ),
        "checksum": (
            "a0c1cc0149e2be9857663d909ca63fe5eacd45562fa748a6c85db494b297823c"
        ),
        "checksum_algorithm": "sha256",
    },
    "darwin": {
        "url": f"{DISTRIBUTE_SOURCE_URL}/openimageio-v3.2.3.0-macos_arm64.tgz",
        "checksum": (
            "0615c6a08c5e0f690650323d5fe8df26bfc5fc74c67a3cbf766c430969aeb963"
        ),
        "checksum_algorithm": "sha256",
    },
}

FileMapping = Tuple[Union[str, io.BytesIO], str]
ADDON_NAME: str = package.name
ADDON_VERSION: str = package.version
ADDON_CLIENT_DIR: Union[str, None] = getattr(package, "client_dir", None)

CURRENT_ROOT: str = os.path.dirname(os.path.abspath(__file__))
SERVER_ROOT: str = os.path.join(CURRENT_ROOT, "server")
FRONTEND_ROOT: str = os.path.join(CURRENT_ROOT, "frontend")
FRONTEND_DIST_ROOT: str = os.path.join(FRONTEND_ROOT, "dist")
DST_DIST_DIR: str = os.path.join("frontend", "dist")
PRIVATE_ROOT: str = os.path.join(CURRENT_ROOT, "private")
PUBLIC_ROOT: str = os.path.join(CURRENT_ROOT, "public")
CLIENT_ROOT: str = os.path.join(CURRENT_ROOT, "client")

VERSION_PY_CONTENT = f'''# -*- coding: utf-8 -*-
"""Package declaring AYON addon '{ADDON_NAME}' version."""
__version__ = "{ADDON_VERSION}"
'''

# Patterns of directories to be skipped for server part of addon
IGNORE_DIR_PATTERNS: List[Pattern] = [
    re.compile(pattern)
    for pattern in {
        # Skip directories starting with '.'
        r"^\.",
        # Skip any pycache folders
        "^__pycache__$"
    }
]

# Patterns of files to be skipped for server part of addon
IGNORE_FILE_PATTERNS: List[Pattern] = [
    re.compile(pattern)
    for pattern in {
        # Skip files starting with '.'
        # NOTE this could be an issue in some cases
        r"^\.",
        # Skip '.pyc' files
        r"\.pyc$"
    }
]


class ZipFileLongPaths(zipfile.ZipFile):
    """Allows longer paths in zip files.

    Regular DOS paths are limited to MAX_PATH (260) characters, including
    the string's terminating NUL character.
    That limit can be exceeded by using an extended-length path that
    starts with the '\\?\' prefix.
    """
    _is_windows = platform.system().lower() == "windows"

    def _extract_member(self, member, tpath, pwd):
        if self._is_windows:
            tpath = os.path.abspath(tpath)
            if tpath.startswith("\\\\"):
                tpath = "\\\\?\\UNC\\" + tpath[2:]
            else:
                tpath = "\\\\?\\" + tpath

        return super()._extract_member(member, tpath, pwd)


def update_pyproject_version(log: logging.Logger) -> None:
    """Update version in pyproject.toml if it exists."""
    pyproject_toml = os.path.join(CURRENT_ROOT, "pyproject.toml")
    if not os.path.exists(pyproject_toml):
        log.info("Did not find pyproject.toml in root directory. Skipping")
        return

    line_idx = None
    new_lines = []
    for idx, line in enumerate(
        Path(pyproject_toml).read_text(encoding="utf-8").splitlines()
    ):
        if line_idx is None and line.startswith("version"):
            line = f'version = "{ADDON_VERSION}"'
            line_idx = idx
        new_lines.append(line)

    if line_idx is None:
        log.info("Failed to find version in pyproject.toml. Skipping.")
        return

    new_lines.append("")
    Path(pyproject_toml).write_text("\n".join(new_lines), encoding="utf-8")


def calculate_file_checksum(filepath, hash_algorithm, chunk_size=10000):
    """Calculate file checksum.

    Args:
        filepath (str): Path to file.
        hash_algorithm (str): Hash algorithm to use.
        chunk_size (int): Size of chunks to read from file.

    Returns:
        str: Checksum of a file.

    """
    func = getattr(hashlib, hash_algorithm)
    hash_obj = func()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            hash_obj.update(chunk)
    return hash_obj.hexdigest()


def download_ffmpeg_archive(downloads_dir: str, log: logging.Logger):
    archive_files_info = []
    for platform_name, platform_info in FFMPEG_SOURCES.items():
        src_url: str = platform_info["url"]
        filename: str = src_url.split("/")[-1]
        archive_path: str = os.path.join(downloads_dir, filename)
        checksum: str = platform_info["checksum"]
        checksum_algorithm: str = platform_info["checksum_algorithm"]
        archive_files_info.append({
            "name": "ffmpeg",
            "filename": filename,
            "checksum": checksum,
            "checksum_algorithm": checksum_algorithm,
            "platform": platform_name,
        })
        if os.path.exists(archive_path):
            file_checksum: str = calculate_file_checksum(
                archive_path, checksum_algorithm)
            if checksum == file_checksum:
                log.debug(f"FFmpeg archive from {src_url} already exists")
                continue
            os.remove(archive_path)

        log.debug(f"FFmpeg archive from {src_url} -> {archive_path}")

        log.info("FFmpeg archive download - started")
        urllib.request.urlretrieve(src_url, archive_path)
        log.info("FFmpeg archive download - finished")

        file_checksum = calculate_file_checksum(
            archive_path, checksum_algorithm)

        if checksum != file_checksum:
            raise Exception(
                f"FFmpeg archive checksum mismatch:"
                f" {file_checksum} != {checksum}"
            )

    return archive_files_info


def download_oiio_archive(downloads_dir: str, log: logging.Logger):
    archive_files_info = []
    for platform_name, platform_info in OIIO_SOURCES.items():
        src_url: str = platform_info["url"]
        filename: str = src_url.split("/")[-1]
        archive_path: str = os.path.join(downloads_dir, filename)
        checksum: str = platform_info["checksum"]
        checksum_algorithm: str = platform_info["checksum_algorithm"]
        archive_files_info.append({
            "name": "oiio",
            "filename": filename,
            "checksum": checksum,
            "checksum_algorithm": checksum_algorithm,
            "platform": platform_name
        })
        if os.path.exists(archive_path):
            file_checksum = calculate_file_checksum(
                archive_path, checksum_algorithm)
            if checksum == file_checksum:
                log.debug(f"OIIO archive from {src_url} already exists")
                continue
            os.remove(archive_path)
        log.debug(f"OIIO archive from {src_url} -> {archive_path}")

        log.info("OIIO archive download - started: %s", src_url)
        urllib.request.urlretrieve(src_url, archive_path)
        log.info(
            "OIIO archive download - finished: %s", archive_path)

        file_checksum = calculate_file_checksum(
            archive_path, checksum_algorithm
        )
        if file_checksum != checksum:
            raise Exception(
                f"OIIO archive checksum mismatch:"
                f" {file_checksum} != {checksum}"
            )

    return archive_files_info


def _get_yarn_executable() -> Union[str, None]:
    cmd = "which"
    if platform.system().lower() == "windows":
        cmd = "where"

    for line in subprocess.check_output(
        [cmd, "yarn"], encoding="utf-8"
    ).splitlines():
        if not line or not os.path.exists(line):
            continue
        try:
            subprocess.call([line, "--version"])
            return line
        except OSError:
            continue
    return None


def safe_copy_file(src_path: str, dst_path: str):
    """Copy file and make sure destination directory exists.

    Ignore if destination already contains directories from source.

    Args:
        src_path (str): File path that will be copied.
        dst_path (str): Path to destination file.
    """

    if src_path == dst_path:
        return

    dst_dir: str = os.path.dirname(dst_path)
    os.makedirs(dst_dir, exist_ok=True)

    shutil.copy2(src_path, dst_path)


def _value_match_regexes(value: str, regexes: Iterable[Pattern]) -> bool:
    return any(
        regex.search(value)
        for regex in regexes
    )


def find_files_in_subdir(
    src_path: str,
    ignore_file_patterns: Optional[List[Pattern]] = None,
    ignore_dir_patterns: Optional[List[Pattern]] = None
) -> List[Tuple[str, str]]:
    """Find all files to copy in subdirectories of given path.

    All files that match any of the patterns in 'ignore_file_patterns' will
        be skipped and any directories that match any of the patterns in
        'ignore_dir_patterns' will be skipped with all subfiles.

    Args:
        src_path (str): Path to directory to search in.
        ignore_file_patterns (Optional[list[Pattern]]): List of regexes
            to match files to ignore.
        ignore_dir_patterns (Optional[list[Pattern]]): List of regexes
            to match directories to ignore.

    Returns:
        list[tuple[str, str]]: List of tuples with path to file and parent
            directories relative to 'src_path'.
    """

    if ignore_file_patterns is None:
        ignore_file_patterns = IGNORE_FILE_PATTERNS

    if ignore_dir_patterns is None:
        ignore_dir_patterns = IGNORE_DIR_PATTERNS
    output: List[Tuple[str, str]] = []
    if not os.path.exists(src_path):
        return output

    hierarchy_queue: collections.deque = collections.deque()
    hierarchy_queue.append((src_path, []))
    while hierarchy_queue:
        item: Tuple[str, str] = hierarchy_queue.popleft()
        dirpath, parents = item
        for name in os.listdir(dirpath):
            path: str = os.path.join(dirpath, name)
            if os.path.isfile(path):
                if not _value_match_regexes(name, ignore_file_patterns):
                    items: List[str] = list(parents)
                    items.append(name)
                    output.append((path, os.path.sep.join(items)))
                continue

            if not _value_match_regexes(name, ignore_dir_patterns):
                items: List[str] = list(parents)
                items.append(name)
                hierarchy_queue.append((path, items))

    return output


def update_client_version(logger):
    """Update version in client code if version.py is present."""
    if not ADDON_CLIENT_DIR:
        return

    version_path: str = os.path.join(
        CLIENT_ROOT, ADDON_CLIENT_DIR, "version.py"
    )
    if not os.path.exists(version_path):
        logger.debug("Did not find version.py in client directory")
        return

    logger.info("Updating client version")
    with open(version_path, "w") as stream:
        stream.write(VERSION_PY_CONTENT)


def build_frontend():
    yarn_executable = _get_yarn_executable()
    if yarn_executable is None:
        raise RuntimeError("Yarn executable was not found.")

    subprocess.run([yarn_executable, "install"], cwd=FRONTEND_ROOT)
    subprocess.run([yarn_executable, "build"], cwd=FRONTEND_ROOT)
    if not os.path.exists(FRONTEND_DIST_ROOT):
        raise RuntimeError(
            "Frontend build failed. Did not find 'dist' folder."
        )


def get_client_files_mapping() -> List[Tuple[str, str]]:
    """Mapping of source client code files to destination paths.

    Example output:
        [
            (
                "C:/addons/MyAddon/version.py",
                "my_addon/version.py"
            ),
            (
                "C:/addons/MyAddon/client/my_addon/__init__.py",
                "my_addon/__init__.py"
            )
        ]

    Returns:
        list[tuple[str, str]]: List of path mappings to copy. The destination
            path is relative to expected output directory.
    """

    # Add client code content to zip
    client_code_dir: str = os.path.join(CLIENT_ROOT, ADDON_CLIENT_DIR)

    return [
        (path, os.path.join(ADDON_CLIENT_DIR, sub_path))
        for path, sub_path in find_files_in_subdir(client_code_dir)
    ]


def get_client_zip_content(log) -> io.BytesIO:
    log.info("Preparing client code zip")
    files_mapping: List[Tuple[str, str]] = get_client_files_mapping()
    stream = io.BytesIO()
    with ZipFileLongPaths(stream, "w", zipfile.ZIP_DEFLATED) as zipf:
        for src_path, subpath in files_mapping:
            zipf.write(src_path, subpath)
    stream.seek(0)
    return stream


def get_base_files_mapping() -> List[FileMapping]:
    filepaths_to_copy: List[FileMapping] = [
        (
            os.path.join(CURRENT_ROOT, "package.py"),
            "package.py"
        )
    ]
    # Go through server, private and public directories and find all files
    for dirpath in (SERVER_ROOT, PRIVATE_ROOT, PUBLIC_ROOT):
        if not os.path.exists(dirpath):
            continue

        dirname = os.path.basename(dirpath)
        for src_file, subpath in find_files_in_subdir(dirpath):
            dst_subpath = os.path.join(dirname, subpath)
            filepaths_to_copy.append((src_file, dst_subpath))

    if os.path.exists(FRONTEND_DIST_ROOT):
        for src_file, subpath in find_files_in_subdir(FRONTEND_DIST_ROOT):
            dst_subpath = os.path.join(DST_DIST_DIR, subpath)
            filepaths_to_copy.append((src_file, dst_subpath))

    pyproject_toml = os.path.join(CLIENT_ROOT, "pyproject.toml")
    if os.path.exists(pyproject_toml):
        filepaths_to_copy.append(
            (pyproject_toml, "private/pyproject.toml")
        )

    return filepaths_to_copy


def copy_client_code(output_dir: str, log: logging.Logger):
    """Copies server side folders to 'addon_package_dir'

    Args:
        output_dir (str): Output directory path.
        log (logging.Logger)

    """
    log.info(f"Copying client for {ADDON_NAME}-{ADDON_VERSION}")

    full_output_path = os.path.join(
        output_dir, f"{ADDON_NAME}_{ADDON_VERSION}"
    )
    if os.path.exists(full_output_path):
        shutil.rmtree(full_output_path)
    os.makedirs(full_output_path, exist_ok=True)

    for src_path, dst_subpath in get_client_files_mapping():
        dst_path = os.path.join(full_output_path, dst_subpath)
        safe_copy_file(src_path, dst_path)

    log.info("Client copy finished")


def copy_addon_package(
    output_dir: str,
    files_mapping: List[FileMapping],
    log: logging.Logger
):
    """Copy client code to output directory.

    Args:
        output_dir (str): Directory path to output client code.
        files_mapping (List[FileMapping]): List of tuples with source file
            and destination subpath.
        log (logging.Logger): Logger object.

    """
    log.info(f"Copying package for {ADDON_NAME}-{ADDON_VERSION}")

    # Add addon name and version to output directory
    addon_output_dir: str = os.path.join(
        output_dir, ADDON_NAME, ADDON_VERSION
    )
    if os.path.isdir(addon_output_dir):
        log.info(f"Purging {addon_output_dir}")
        shutil.rmtree(addon_output_dir)

    os.makedirs(addon_output_dir, exist_ok=True)

    # Copy server content
    for src_file, dst_subpath in files_mapping:
        dst_path: str = os.path.join(addon_output_dir, dst_subpath)
        dst_dir: str = os.path.dirname(dst_path)
        os.makedirs(dst_dir, exist_ok=True)
        if isinstance(src_file, io.BytesIO):
            with open(dst_path, "wb") as stream:
                stream.write(src_file.getvalue())
        else:
            safe_copy_file(src_file, dst_path)

    log.info("Package copy finished")


def create_addon_package(
    output_dir: str,
    files_mapping: List[FileMapping],
    log: logging.Logger
):
    log.info(f"Creating package for {ADDON_NAME}-{ADDON_VERSION}")

    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(
        output_dir, f"{ADDON_NAME}-{ADDON_VERSION}.zip"
    )

    with ZipFileLongPaths(output_path, "w", zipfile.ZIP_DEFLATED) as zipf:
        # Copy server content
        for src_file, dst_subpath in files_mapping:
            if isinstance(src_file, io.BytesIO):
                zipf.writestr(dst_subpath, src_file.getvalue())
            else:
                zipf.write(src_file, dst_subpath)

    log.info("Package created")


def main(
    output_dir: Optional[str] = None,
    skip_zip: Optional[bool] = False,
    only_client: Optional[bool] = False
):
    log: logging.Logger = logging.getLogger("create_package")
    log.info("Package creation started")

    update_pyproject_version(log)

    downloads_dir = os.path.join(CURRENT_ROOT, "downloads")
    os.makedirs(downloads_dir, exist_ok=True)

    ffmpeg_files_info = download_ffmpeg_archive(downloads_dir, log)
    oiio_files_info = download_oiio_archive(downloads_dir, log)
    files_info = ffmpeg_files_info + oiio_files_info

    files_info_stream = io.BytesIO(json.dumps(files_info).encode())

    if not output_dir:
        output_dir = os.path.join(CURRENT_ROOT, "package")

    has_client_code = bool(ADDON_CLIENT_DIR)
    if has_client_code:
        client_dir: str = os.path.join(CLIENT_ROOT, ADDON_CLIENT_DIR)
        if not os.path.exists(client_dir):
            raise RuntimeError(
                f"Client directory was not found '{client_dir}'."
                " Please check 'client_dir' in 'package.py'."
            )
        update_client_version(log)

    if only_client:
        if not has_client_code:
            raise RuntimeError("Client code is not available. Skipping")

        copy_client_code(output_dir, log)
        return

    log.info(f"Preparing package for {ADDON_NAME}-{ADDON_VERSION}")

    if os.path.exists(FRONTEND_ROOT):
        build_frontend()

    files_mapping: List[FileMapping] = [
        (
            os.path.join(downloads_dir, file_info["filename"]),
            os.path.join("private", file_info["filename"])
        )
        for file_info in files_info
    ]
    files_mapping.append((
        files_info_stream,
        os.path.join("private", "files_info.json")
    ))
    files_mapping.extend(get_base_files_mapping())

    if has_client_code:
        files_mapping.append(
            (get_client_zip_content(log), "private/client.zip")
        )

    # Skip server zipping
    if skip_zip:
        copy_addon_package(output_dir, files_mapping, log)
    else:
        create_addon_package(output_dir, files_mapping, log)

    log.info("Package creation finished")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-zip",
        dest="skip_zip",
        action="store_true",
        help=(
            "Skip zipping server package and create only"
            " server folder structure."
        )
    )
    parser.add_argument(
        "-o", "--output",
        dest="output_dir",
        default=None,
        help=(
            "Directory path where package will be created"
            " (Will be purged if already exists!)"
        )
    )
    parser.add_argument(
        "--only-client",
        dest="only_client",
        action="store_true",
        help=(
            "Extract only client code. This is useful for development."
            " Requires '-o', '--output' argument to be filled."
        )
    )
    parser.add_argument(
        "--debug",
        dest="debug",
        action="store_true",
        help="Debug log messages."
    )

    args = parser.parse_args(sys.argv[1:])
    level = logging.INFO
    if args.debug:
        level = logging.DEBUG
    logging.basicConfig(level=level)
    main(args.output_dir, args.skip_zip, args.only_client)
