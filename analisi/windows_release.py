"""Names and selection of the public Windows release assets."""

from dataclasses import dataclass
import re

from ._version import RELEASE_CHANNEL, VERSION


RELEASES_URL = "https://github.com/realfulvio/Trama/releases"
_RELEASES_API_BASE = "https://api.github.com/repos/realfulvio/Trama/releases"
RELEASES_API = _RELEASES_API_BASE + "?per_page=20"
STABLE_RELEASE_API = _RELEASES_API_BASE + "/latest"
INSTALLER_APP_ID = "{7EC53091-8938-42DC-A484-5D3BEB34719F}"
MAX_UPDATE_BYTES = 2 * 1024**3
_VERSION_RE = re.compile(r"(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})")
_DIGEST_RE = re.compile(r"sha256:([a-fA-F0-9]{64})")


def windows_asset_name(version, installed=False):
    extension = "-Setup.exe" if installed else ".zip"
    return f"Trama-{version}-Windows-x64{extension}"


@dataclass(frozen=True)
class WindowsRelease:
    version: str
    beta: bool
    notes_url: str
    download_url: str | None
    size: int | None = None
    sha256: str | None = None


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
        if not isinstance(assets, list):
            assets = []
        package = next(
            (asset for asset in assets if isinstance(asset, dict)
             and asset.get("name") == asset_name and asset.get("state") == "uploaded"
             and asset.get("browser_download_url") == url), None)
        size = sha256 = None
        if package is not None:
            length, digest = package.get("size"), package.get("digest")
            match = _DIGEST_RE.fullmatch(digest) if isinstance(digest, str) else None
            if match and type(length) is int and 0 < length <= MAX_UPDATE_BYTES:
                size, sha256 = length, match[1].lower()
        newest = WindowsRelease(version, beta, f"{RELEASES_URL}/tag/{tag}",
                                url if package is not None else None, size, sha256)
        current_version = number
    return newest
