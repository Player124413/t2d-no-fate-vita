"""Terminator 2D: NO FATE's own paths, constants and build switches, on top of vitakit.common.

Shared tools (Unity 2018.2's extracted files, AssetRipper, .NET 8, Mono.Cecil, vita-parse-core) come from
vitakit.home.HOME (%LOCALAPPDATA%\\vita-port-kit). T2D-specific tools (Rewind, .NET 10, Unity 6, MSVC) stay in
PORT_EXTERNAL (tools/external).
"""

import os
from pathlib import Path

from vitakit import common as _kit
from vitakit.common import *  # noqa: F403
from vitakit.common import Switch, add_switches


def __getattr__(name):
    return getattr(_kit, name)


# T2D-specific tools stay under this checkout's tools/external (vitakit.common.EXTERNAL is the shared home).
PORT_EXTERNAL = _kit.TOOLS / 'external'

GAME_NAME = 'Terminator 2D NO FATE'
GAME_EXE = f'{GAME_NAME}.exe'
GAME_DATA = f'{GAME_NAME}_Data'
METADATA = Path(GAME_DATA) / 'il2cpp_data' / 'Metadata' / 'global-metadata.dat'
# Steam build 24040403's global-metadata.dat SHA-256 (GameAssembly.dll's is in port.toml [doctor.game_code]).
GAME_METADATA_SHA256 = 'fed567b826eff1310181c843ac25b449cc8119709329f5cedc177640521022be'

# Rewind (Apache-2.0), which recovers the game's IL from GameAssembly.dll and global-metadata.dat: this
# project's fork of github.com/ratman-bit/Rewind-IL2CPP-Decompiler, cloned at a pinned commit into
# tools/external/rewind and built with the pinned .NET 10 SDK. setup_steps.py records what it built from
# in REWIND_STAMP, so a new commit rebuilds it. REWIND_REPOSITORY clones from another URL or a local clone
# instead; the commit is still REWIND_COMMIT.
REWIND_REPOSITORY = os.environ.get('REWIND_REPOSITORY') or 'https://github.com/xob0t/Rewind-IL2CPP-Decompiler'
REWIND_COMMIT = '39afe895ec48dc68ee4119e7442b643dd8b5569f'
REWIND = PORT_EXTERNAL / 'rewind'
REWIND_EXE = REWIND / 'src' / 'Rewind.Cli' / 'bin' / 'Release' / 'net10.0' / 'rewind.exe'
REWIND_STAMP = REWIND / '.t2d-build.txt'
# The signature library for the game's exact Unity (built by tools/assess/sigtest and pdbsyms.py, shipped
# here); without it, Rewind picks the nearest of its own libraries (6000.0.85f2), which recovers less.
REWIND_SIGNATURES = _kit.TOOLS / 'rewind' / 'signatures' / f'unity-{_kit.SOURCE_VERSION}-windows-x64.sig'

# .NET 10 SDK for Rewind (Microsoft's zip, pinned to Microsoft's release metadata SHA-512).
DOTNET10_VERSION = '10.0.404'
DOTNET10 = PORT_EXTERNAL / 'dotnet10'
DOTNET10_ZIP = (
    f'https://builds.dotnet.microsoft.com/dotnet/Sdk/{DOTNET10_VERSION}/dotnet-sdk-{DOTNET10_VERSION}-win-x64.zip',
    '330ddd2665b43cd2e428216a0d8ea1ac7bb19b5434fdc530e62010dc3b52823a620bf95489d628e1ed6f5122401793ee4887cca4a019122361a1231497f632ee',
)
# The machine's NuGet config may have no sources; the restores name nuget.org.
NUGET_SOURCE = 'https://api.nuget.org/v3/index.json'

add_switches(
    {
        # The texture pages as PNGs imported as RGBA 4444, or as raw texels Atlas.cs loads (atlas/step.py).
        'T2D_ATLAS_PAGES': Switch('project', 'png raw', 'png', 'png'),
        # A diagnostic build: every game method records itself, and the log lists the last ones under each error
        # (rewriter/Trace.cs, compat/Trace.cs). For finding where an exception comes from; not for measuring.
        'T2D_TRACE': Switch('code', '0 1', '0', '0'),
    }
)
