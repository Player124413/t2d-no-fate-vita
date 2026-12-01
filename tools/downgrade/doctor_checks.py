"""Terminator 2D: NO FATE's own doctor checks (port.toml [doctor] module): Git, global-metadata.dat,
the .NET 10 SDK, Rewind and its Unity 6000.0.60f1 signature library."""

import shutil
from pathlib import Path

from common import (
    DOTNET10,
    DOTNET10_VERSION,
    GAME_METADATA_SHA256,
    METADATA,
    REWIND_COMMIT,
    REWIND_EXE,
    REWIND_SIGNATURES,
    REWIND_STAMP,
    ROOT,
    SOURCE_VERSION,
    file_hash,
)
from vitakit.downgrade.doctor import Check, dotnet_sdks, read_text, setup_command


def rewind_build_key():
    """What Rewind's build depends on: the pinned commit of the fork and the .NET 10 SDK."""
    return f'commit {REWIND_COMMIT}\ndotnet {DOTNET10_VERSION}\n'


def check_git():
    found = shutil.which('git')
    return Check('Git', bool(found), found or 'not on PATH (setup.py clones Rewind with it)', 'winget install Git.Git')


def check_metadata(game: Path):
    """Verify the IL2CPP global-metadata.dat beside GameAssembly.dll (vitakit checks GameAssembly.dll alone)."""
    path = game / METADATA
    fix = f'{setup_command()} --game <the folder with Terminator 2D NO FATE.exe>'
    if not path.exists():
        return Check('IL2CPP metadata', False, f'no {METADATA.as_posix()} in {game}', fix)
    actual = file_hash(path)
    if actual != GAME_METADATA_SHA256:
        return Check(
            'IL2CPP metadata',
            False,
            f'{path}: SHA-256 differs from Steam build 24040403; Rewind may recover it, but nothing checked it',
            'update the game, or have Steam verify its files',
            required=False,
        )
    return Check('IL2CPP metadata', True, f'{METADATA.as_posix()} (Steam build 24040403)')


def check_dotnet10():
    sdks = [v for v in dotnet_sdks(DOTNET10) if v.startswith('10.')]
    ok = (DOTNET10 / 'dotnet.exe').exists() and bool(sdks)
    return Check(
        '.NET 10 SDK',
        ok,
        f'{DOTNET10} (SDK {", ".join(sdks)})' if ok else f'no .NET 10 SDK in {DOTNET10} (Rewind)',
        setup_command(),
    )


def check_rewind():
    fix = setup_command()
    if not REWIND_EXE.exists():
        return Check('Rewind', False, f'not built ({REWIND_EXE})', fix)
    stamp = read_text(REWIND_STAMP)
    if stamp != rewind_build_key():
        return Check('Rewind', False, 'built from another commit; setup.py builds it again', fix)
    return Check('Rewind', True, f'{REWIND_COMMIT[:7]} ({REWIND_EXE.parent})')


def check_signatures():
    return Check(
        f'Rewind signatures for {SOURCE_VERSION}',
        REWIND_SIGNATURES.exists(),
        str(REWIND_SIGNATURES.relative_to(ROOT))
        if REWIND_SIGNATURES.exists()
        else "not in the repository; recover falls back on Rewind's nearest library, which recovers less",
        required=False,
    )


def checks(_targets, game: Path):
    return [
        check_git(),
        check_metadata(game),
        check_dotnet10(),
        check_rewind(),
        check_signatures(),
    ]
