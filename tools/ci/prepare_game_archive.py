"""Download and safely extract a user's Windows IL2CPP game ZIP for the GitHub Actions workflow."""

from __future__ import annotations

import argparse
import http.client
import os
import shutil
import stat
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

GAME_NAME = 'Terminator 2D NO FATE'
GAME_DATA = f'{GAME_NAME}_Data'
METADATA = Path('il2cpp_data') / 'Metadata' / 'global-metadata.dat'
CHUNK_SIZE = 1024 * 1024


class HttpsOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Do not allow an HTTPS download to be redirected to clear-text HTTP."""

    def redirect_request(self, request, response, code, message, headers, new_url):
        if urllib.parse.urlsplit(new_url).scheme.lower() != 'https':
            raise urllib.error.URLError('Redirected download is not HTTPS')
        return super().redirect_request(request, response, code, message, headers, new_url)


def validate_url(value: str) -> str:
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme.lower() != 'https' or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('The game ZIP URL must be a direct HTTPS link without embedded credentials.')
    return value


def download_zip(url: str, destination: Path) -> None:
    """Stream the remote ZIP to disk. Never print the URL (it may contain a private query string)."""
    request = urllib.request.Request(url, headers={'User-Agent': 't2d-no-fate-vita-restore/1.0'})
    opener = urllib.request.build_opener(HttpsOnlyRedirectHandler())
    transferred = 0
    try:
        with opener.open(request, timeout=60) as response, destination.open('wb') as archive:
            if urllib.parse.urlsplit(response.geturl()).scheme.lower() != 'https':
                raise ValueError('The game ZIP download did not end on HTTPS.')
            while chunk := response.read(CHUNK_SIZE):
                archive.write(chunk)
                transferred += len(chunk)
                if transferred and transferred % (256 * CHUNK_SIZE) < CHUNK_SIZE:
                    print(f'Downloaded {transferred / (1024**3):.1f} GiB', file=sys.stderr, flush=True)
    except ValueError:
        destination.unlink(missing_ok=True)
        raise
    except (urllib.error.URLError, http.client.HTTPException, OSError, EOFError) as exc:
        destination.unlink(missing_ok=True)
        raise RuntimeError(
            f'Could not download the game ZIP ({type(exc).__name__}). '
            'Check that the link is direct, public, and reachable.'
        ) from None


def safe_member_path(name: str, destination: Path) -> Path:
    """Resolve a ZIP member inside destination, rejecting traversal and Windows absolute paths."""
    if '\x00' in name:
        raise ValueError('The ZIP contains a filename with a null byte.')
    normalized = name.replace('\\', '/')
    relative = PurePosixPath(normalized)
    if relative.is_absolute() or not relative.parts or any(part in ('', '.', '..') for part in relative.parts):
        raise ValueError(f'The ZIP contains an unsafe path: {name!r}.')
    reserved = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
    if any(
        ':' in part
        or part.endswith(('.', ' '))
        or part.split('.', 1)[0].upper() in reserved
        or any(ord(char) < 32 for char in part)
        for part in relative.parts
    ):
        raise ValueError(f'The ZIP contains a path that is not safe on Windows: {name!r}.')
    target = destination.joinpath(*relative.parts)
    if not target.resolve().is_relative_to(destination.resolve()):
        raise ValueError(f'The ZIP contains a path outside the extraction folder: {name!r}.')
    return target


def extract_zip(archive: Path, destination: Path) -> None:
    """Extract regular files only, rejecting links, duplicate Windows paths and traversal attempts."""
    destination.mkdir(parents=True)
    seen_files: set[str] = set()
    try:
        with zipfile.ZipFile(archive) as zipped:
            for member in zipped.infolist():
                target = safe_member_path(member.filename, destination)
                mode = member.external_attr >> 16
                file_type = stat.S_IFMT(mode)
                if stat.S_ISLNK(mode) or file_type not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise ValueError(f'The ZIP contains a special file: {member.filename!r}.')
                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                key = str(target.relative_to(destination)).casefold()
                if key in seen_files:
                    raise ValueError(f'The ZIP contains a duplicate filename: {member.filename!r}.')
                seen_files.add(key)
                target.parent.mkdir(parents=True, exist_ok=True)
                with zipped.open(member) as source, target.open('xb') as output:
                    shutil.copyfileobj(source, output, length=CHUNK_SIZE)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, RuntimeError) as exc:
        raise ValueError(f'The download is not a readable, complete ZIP archive ({type(exc).__name__}).') from None


def find_game_root(extracted: Path) -> Path:
    matches = []
    for assembly in extracted.rglob('GameAssembly.dll'):
        candidate = assembly.parent
        if (candidate / GAME_DATA / METADATA).is_file():
            matches.append(candidate)
    if len(matches) != 1:
        detail = 'no' if not matches else 'more than one'
        raise ValueError(
            f'Could not identify exactly one {GAME_NAME} game folder in the ZIP '
            f'({detail} valid IL2CPP game folder found). '
            f'Expected GameAssembly.dll and {GAME_DATA}/{METADATA.as_posix()}.'
        )
    return matches[0]


def prepare(url: str, destination: Path) -> Path:
    """Download, validate and unpack a ZIP into a fresh destination; return the actual game folder."""
    validate_url(url)
    destination = destination.resolve()
    if destination.exists():
        raise ValueError(f'The extraction destination already exists: {destination}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix='t2d-game-', dir=destination.parent))
    archive = staging / 'game.zip'
    extracted = staging / 'extracted'
    try:
        print('Downloading game ZIP...', file=sys.stderr, flush=True)
        download_zip(url, archive)
        print('Extracting and validating the game ZIP...', file=sys.stderr, flush=True)
        extract_zip(archive, extracted)
        game_root = find_game_root(extracted)
        relative_root = game_root.relative_to(extracted)
        os.replace(extracted, destination)
        result = destination / relative_root
        if any(char in str(result) for char in '\r\n'):
            raise ValueError('The game folder path contains a newline and cannot be passed to GitHub Actions.')
        return result
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True, help='direct HTTPS URL of the game ZIP')
    parser.add_argument('--destination', required=True, type=Path, help='new folder for the extracted archive')
    parser.add_argument(
        '--github-output',
        type=Path,
        help='append the detected game_root to this GitHub Actions output file',
    )
    args = parser.parse_args()
    try:
        root = prepare(args.url, args.destination)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1
    print(f'Validated game folder: {root}', file=sys.stderr)
    if args.github_output:
        with args.github_output.open('a', encoding='utf-8', newline='') as output:
            output.write(f'game_root={root}\n')
    else:
        print(root)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
