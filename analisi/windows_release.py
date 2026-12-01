"""Names and selection of the public Windows release assets."""

from dataclasses import dataclass
import re

from ._version import RELEASE_CHANNEL, VERSION


RELEASES_URL = "https://github.com/realfulvio/Trama/releases"
RELEASES_API = "https://api.github.com/repos/realfulvio/Trama/releases?per_page=20"
INSTALLER_APP_ID = "{7EC53091-8938-42DC-A484-5D3BEB34719F}"
_VERSION_RE = re.compile(r"(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})")


def windows_asset_name(version, installed=False):
    extension = "-Setup.exe" if installed else ".zip"
    return f"Trama-{version}-Windows-x64{extension}"


@dataclass(frozen=True)
class WindowsRelease:
    version: str
    beta: bool
    notes_url: str
    download_url: str | None


def newer_release(releases, *, installed, current=VERSION, channel=RELEASE_CHANNEL):
    """Choose the latest published version in the current channel, in numeric order."""
    if not isinstance(releases, list):
        raise ValueError("Invalid release list")
    current_version = tuple(map(int, current.split(".")))
    newest = None
    for release in releases:
        if not isinstance(release, dict) or release.get("draft") is not False:
            continue
        beta = release.get("prerelease")
        tag = release.get("tag_name")
        if type(beta) is not bool or (beta and channel != "beta") or not isinstance(tag, str):
            continue
        version = tag[1:] if tag.startswith("v") else ""
        if not _VERSION_RE.fullmatch(version):
            continue
        number = tuple(map(int, version.split(".")))
        if number <= current_version:
            continue
        asset_name = windows_asset_name(version, installed)
        url = f"{RELEASES_URL}/download/{tag}/{asset_name}"
        assets = release.get("assets", [])
        downloadable = isinstance(assets, list) and any(
            isinstance(asset, dict)
            and asset.get("name") == asset_name
            and asset.get("state") == "uploaded"
            and asset.get("browser_download_url") == url
            for asset in assets
        )
        newest = WindowsRelease(version, beta, f"{RELEASES_URL}/tag/{tag}", url if downloadable else None)
        current_version = number
    return newest
