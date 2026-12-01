"""Terminator 2D: NO FATE's own setup steps (port.toml [setup] module): the .NET 10 SDK and this
project's fork of Rewind, installed in tools/external/ (not shared with other ports)."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from common import (
    DOTNET10,
    DOTNET10_VERSION,
    DOTNET10_ZIP,
    NUGET_SOURCE,
    PORT_EXTERNAL,
    REWIND,
    REWIND_COMMIT,
    REWIND_EXE,
    REWIND_REPOSITORY,
    REWIND_STAMP,
    ROOT,
    WORK,
    download,
    finish_deleting,
    replace_path,
)
from common import DOWNLOADS as DOWNLOAD_DIR
from doctor_checks import check_dotnet10, rewind_build_key
from vitakit.downgrade import doctor, lock, progress
from vitakit.setup import extract_zip

SETUP_LOCK_WAIT = 6 * 3600  # how long setup waits for another job's pipeline (build.py's default)
DOWNLOADS = {'dotnet10': DOTNET10_ZIP}


def git_common_dir(folder):
    """The resolved git common directory (the main .git folder) of the repository folder is in, or None."""
    out = subprocess.run(
        ['git', '-C', str(folder), 'rev-parse', '--path-format=absolute', '--git-common-dir'],
        capture_output=True,
        text=True,
        check=False,
    )
    if out.returncode or not out.stdout.strip():
        return None
    return os.path.normcase(os.path.realpath(out.stdout.strip()))


def foreign_rewind(rewind: Path, external: Path, root: Path):
    """Why the Rewind folder isn't setup's own, or None when it is. Setup points its clone's origin elsewhere,
    checks out with --force and cleans with -fdx: through a link (a junction to the fork's own clone, say, or a
    tools/external linked to some other folder) that would rewrite another checkout. Its own is: rewind itself no
    link, its tools/external that of a checkout of this repository (a worktree's junction to the main checkout's is
    fine), and when a clone, a clone of its own (.git a folder, not a worktree sharing another clone's config) whose
    top level is rewind itself."""
    real = Path(os.path.realpath(rewind))
    real_external = Path(os.path.realpath(external))

    def same(a, b):
        return os.path.normcase(str(a)) == os.path.normcase(str(b))

    if rewind.is_symlink() or rewind.is_junction() or not same(real, real_external / rewind.name):
        return f'{rewind} is a link to {real}'
    if not same(real_external, os.path.abspath(external)):
        checkout = real_external.parent.parent
        if real_external.parent.name != 'tools' or git_common_dir(checkout) != git_common_dir(root):
            return f'{external} is a link to {real_external}, not the tools/external of a checkout of this repository'
    if (rewind / '.git').exists():
        if not (rewind / '.git').is_dir():
            return f"{rewind} is a git worktree of another clone, whose settings setup's changes would rewrite"
        top = subprocess.run(
            ['git', '-C', str(rewind), 'rev-parse', '--show-toplevel'], capture_output=True, text=True, check=False
        ).stdout.strip()
        if not top or not same(Path(os.path.realpath(top)), real):
            return f"{rewind}'s repository is {top or 'unreadable'}, not {rewind}"
    return None


def install_dotnet10(setup):
    """The .NET 10 SDK Rewind builds and runs on, into tools/external/dotnet10."""
    check = check_dotnet10()
    if check.ok:
        setup.say('dotnet10', f'already installed ({check.detail})')
        return
    url, sha512 = DOTNET10_ZIP
    if setup.args.dry_run:
        setup.say('dotnet10', f'would download {url} and extract it into {DOTNET10}')
        return
    archive = download(url, DOWNLOAD_DIR / url.rsplit('/', 1)[1], sha512)
    partial = DOTNET10.with_name(DOTNET10.name + '.part')
    if partial.exists():
        shutil.rmtree(partial)
    with progress.step(f'Extracting {archive.name}'):
        extract_zip(archive, partial)
    if DOTNET10.exists():
        shutil.rmtree(DOTNET10)
    replace_path(partial, DOTNET10, attempts=20)  # a virus scanner can hold a folder just written
    if not setup.args.keep_downloads:
        archive.unlink()
    setup.say('dotnet10', f'.NET SDK installed into {DOTNET10}')


def install_rewind(setup):
    """This project's fork of Rewind at REWIND_COMMIT, built with the .NET 10 SDK. An existing clone is
    pointed at REWIND_REPOSITORY, fetched and checked out at the commit, with local changes dropped."""
    key = rewind_build_key()
    if REWIND_EXE.exists() and doctor.read_text(REWIND_STAMP) == key:
        setup.say('rewind', f'already built at {REWIND_COMMIT[:7]} ({REWIND_EXE.parent})')
        return
    if setup.args.dry_run:
        setup.say(
            'rewind',
            f'would clone {REWIND_REPOSITORY} at {REWIND_COMMIT[:7]} into {REWIND} '
            f'and build it with .NET {DOTNET10_VERSION}',
        )
        return
    git = shutil.which('git')
    if not git:
        sys.exit('Rewind: Git is not on PATH; install it (winget install Git.Git) and run setup again')
    problem = foreign_rewind(REWIND, PORT_EXTERNAL, ROOT)
    if problem:
        sys.exit(f'Rewind: {problem}; setup changes nothing there (remove it, or point it at a clone of its own)')
    if not (REWIND / '.git').exists():
        if REWIND.exists():
            shutil.rmtree(REWIND)
        with progress.step('Cloning Rewind'):
            subprocess.run([git, 'clone', '--quiet', REWIND_REPOSITORY, str(REWIND)], check=True)
    else:
        # A clone made before the switch to the fork (or from another REWIND_REPOSITORY) fetches from here now.
        subprocess.run([git, '-C', str(REWIND), 'remote', 'set-url', 'origin', REWIND_REPOSITORY], check=True)
        with progress.step('Fetching Rewind'):
            subprocess.run([git, '-C', str(REWIND), 'fetch', '--quiet', 'origin'], check=False)
    # The pinned commit, with nothing else in the working tree.
    subprocess.run([git, '-C', str(REWIND), 'checkout', '--quiet', '--force', REWIND_COMMIT], check=True)
    subprocess.run([git, '-C', str(REWIND), 'clean', '--quiet', '-fdx', '-e', 'bin/', '-e', 'obj/'], check=True)
    dotnet = DOTNET10 / 'dotnet.exe'
    project = REWIND / 'src' / 'Rewind.Cli' / 'Rewind.Cli.csproj'
    log_path = WORK / 'rewind-build.log'
    REWIND_STAMP.unlink(missing_ok=True)
    progress.run(
        'Building Rewind',
        [dotnet, 'build', '-c', 'Release', '--disable-build-servers', '--source', NUGET_SOURCE, project],
        log_path,
    )
    if not REWIND_EXE.exists():
        sys.exit(f'Rewind: the build wrote no {REWIND_EXE}; see {log_path}')
    REWIND_STAMP.write_text(key, encoding='utf-8')
    setup.say('rewind', f'built at {REWIND_COMMIT[:7]} ({REWIND_EXE.parent})')


def steps(setup):
    """Install .NET 10 and Rewind under the vita-build lock so two setups never race on tools/external/rewind."""
    holder = f'setup.py {os.getpid()}: rewind'
    locking = not setup.args.dry_run and not lock.ours('vita-build')
    if locking:
        WORK.mkdir(parents=True, exist_ok=True)
    if locking and lock.take('vita-build', holder, SETUP_LOCK_WAIT, process=True) != 0:
        sys.exit(f'setup: another job held the vita-build lock for {SETUP_LOCK_WAIT} s; try again later')
    try:
        if not setup.args.dry_run:
            finish_deleting(PORT_EXTERNAL)
        install_dotnet10(setup)
        install_rewind(setup)
    finally:
        if locking:
            lock.release('vita-build', holder)
