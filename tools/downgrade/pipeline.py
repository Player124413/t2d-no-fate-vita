"""Translate the Steam release of Terminator 2D: NO FATE (Unity 6000.0, IL2CPP) into a Unity 2018.2 project
and a PS Vita player.

    uv run tools/downgrade/pipeline.py recover

Stages, each runnable alone:
  recover  Rewind recovers the game's assemblies from GameAssembly.dll and global-metadata.dat into
           work/recover/assemblies, with the signature library for the game's Unity
           (tools/rewind/signatures). Assemblies only, no C# source.
  rip      AssetRipper exports the game as a 2018.2 project into work/rip-<version>, from a Mono-layout
           copy of the game in work/rip-input (its data files, Rewind's assemblies in Managed/), so the
           export keeps the method bodies.
  code     Rewrite Rewind's assemblies for the target (DowngradeAssemblies.cs, T2DCompat) into
           work/assemblies-<version>-vita; prints what does not resolve and the methods Rewind left
           gaps in.
  project  Assemble work/t2d-<version>-vita: the export with the rewritten assemblies, the settings rules
           (asset_rules.py), the shaders from tools/downgrade/shaders over AssetRipper's dummies, audio
           rules and repacked texture atlases.
  build    Build the PS Vita player into builds/t2d-<version>-vita without running Unity (vitakit.builder).
  package  Turn the build into builds/t2d-<version>-vita.vpk, with the LiveArea art (livearea.py).

T2D_* environment variables switch parts of the stages on and off: common.BUILD_SWITCHES lists them.
"""

import argparse
import hashlib
import os
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

import asset_rules
import common  # registers T2D_* build switches and Rewind paths
from vitakit.common import (
    ASSETRIPPER,
    build_switches,
    describe_switches,
    file_hash,
    game_data,
    log,
    meta_of,
    rewritten_folder,
    walk,
)
from vitakit.downgrade import progress
from vitakit.downgrade.pipeline import (
    PLUGIN_META,
    Pipeline,
    Rule,
    link_xml_rule,
    package_vita,  # noqa: F401
    reproducible_player_data,  # noqa: F401
    sync_tree,
)

# ---------------------------------------------------------------- constants

METADATA = Path('il2cpp_data') / 'Metadata' / 'global-metadata.dat'
# The game's assemblies the port carries; the rest of Rewind's 44 (mscorlib, the engine modules) come from
# Unity 2018.2.
GAME_ASSEMBLIES = ['Assembly-CSharp', 'InControl', 'Steamworks']
# REWIND_* variables that don't change what Rewind writes: setup's clone URL, and its thread count.
REWIND_ENV_NOT_OUTPUT = {'REWIND_REPOSITORY', 'REWIND_THREADS', 'REWIND_UTF8_OUTPUT'}
# The game's data folder holds the IL2CPP build's code and native plugins too, which the Mono layout has no use for.
RIP_INPUT_SKIPPED = {'il2cpp_data', 'Plugins'}
# The rewriter's lines that are problems: what doesn't resolve, rules that matched nothing, roots not found.
PROBLEMS = ('UNRESOLVED', 'NO MATCH', 'MISSING')
CODE_REPORT = 'code-report.txt'
# The rewriter's exit code, beside the assemblies it wrote: build checks it before the builder's long data step.
REWRITER_EXIT = 'rewriter-exit.txt'
# Files in the rewriter's folders that are not rewriter parts.
NOT_REWRITER_PARTS = {'RepairsMain.cs'}


def rewind_env():
    """The REWIND_* variables set for this run (REWIND_NO_EARLY_COPIED_OBJECTS and the other switches, the traces),
    as name=value lines: they can change the recovered code, so they are part of the stamp."""
    return sorted(
        f'{name.upper()}={value}'
        for name, value in os.environ.items()
        if name.upper().startswith('REWIND_') and name.upper() not in REWIND_ENV_NOT_OUTPUT
    )


def rewind_status(line):
    """The note while Rewind runs: its log's last line, but for the bodies, most of its time (50 s of 80), which it
    logs only when done."""
    return 'recovering the method bodies' if line.startswith('rebuilt ') else line


class T2D(Pipeline):
    compat_parts = [  # noqa: RUF012
        'kit:Compat2018.cs',
        'Unity6Shims.cs',
        'compat/Display.cs',
        'compat/Flags.cs',
        'compat/FreeMemory.cs',
        'compat/Gc.cs',
        'compat/InControl.cs',
        'compat/Keys.cs',
        'compat/Log.cs',
        'compat/Pad.cs',
        'compat/Probe.cs',
        'compat/Saves.cs',
        'compat/Sounds.cs',
        'compat/Steamworks.cs',
        'compat/Store.cs',
        'compat/TextMemo.cs',
        'compat/Trace.cs',
        'compat/Window.cs',
        'atlas/compat/Atlas.cs',
        'spritebatch/compat/SpriteBatch.cs',
        'audio/compat/SoundLoads.cs',
    ]
    compat_modules = [  # noqa: RUF012
        'AudioModule',
        'ImageConversionModule',
        'IMGUIModule',
        'TextRenderingModule',
        'UIModule',
        'UnityWebRequestModule',
        'UnityWebRequestAudioModule',
        'JSONSerializeModule',
    ]
    rewriter_parts = [  # noqa: RUF012
        'kit:DowngradeAssemblies.cs',
        'DowngradeAssemblies.cs',
        'kit:rewriter/Redirect.cs',
        'kit:rewriter/Runtime.cs',
        'rewriter/RewindGaps.cs',
        'kit:rewriter/Stack.cs',
        'rewriter/GapTyping.cs',
        'rewriter/SplitMethods.cs',
        'rewriter/MenuCursor.cs',
        'rewriter/MenuStrings.cs',
        'rewriter/Trace.cs',
        'compat/rewriter/PlatformRules.cs',
        'compat/rewriter/PlatformPasses.cs',
        'atlas/rewriter/AtlasPatches.cs',
        'spritebatch/rewriter/SpriteBatchPatches.cs',
        'audio/rewriter/AudioPatches.cs',
        'repairs/Engine.cs',
        'repairs/Edit.cs',
        'repairs/IL.cs',
        'repairs/Support.cs',
        'repairs/Expr.cs',
        'repairs/KnownBits.cs',
        'repairs/Patterns.cs',
        'repairs/RewriterHook.cs',
        'repairs/rules/Barriers.cs',
        'repairs/rules/Bosses.cs',
        'repairs/rules/Calls.cs',
        'repairs/rules/ControlsExplanation.cs',
        'repairs/rules/EndScreen.cs',
        'repairs/rules/HaxeRuntime.cs',
        'repairs/rules/Highscores.cs',
        'repairs/rules/Inlined.cs',
        'repairs/rules/Invokers.cs',
        'repairs/rules/Levels.cs',
        'repairs/rules/Menus.cs',
        'repairs/rules/MissingArgs.cs',
        'repairs/rules/OneCharStrings.cs',
        'repairs/rules/Saves.cs',
        'repairs/rules/Scripts.cs',
        'repairs/rules/UntypedFields.cs',
        'foldback/Bindings.cs',
        'foldback/ClassLibrary.cs',
        'foldback/Foldback.cs',
    ]
    rewriter_defines = ('VITAKIT_OBSOLETE_AS_MISSING',)
    kit_editor_scripts = []  # noqa: RUF012 - no editor scripts in T2D's project
    roots = ['Assembly-CSharp', '-InControl', '-Steamworks']  # noqa: RUF012
    # Steamworks is excluded via '-Steamworks' in roots (its types go to T2DCompat); nothing needs StubAssembly.
    stubbed_on = {}  # noqa: RUF012
    assembly_names = {'Recovered.T2D': 'Assembly-CSharp'}  # noqa: RUF012
    stages = ['recover', 'rip', 'code', 'project', 'build', 'package']  # noqa: RUF012

    # ------------------------------------------------------------ recover

    @property
    def recover_dir(self):
        return self.work / 'recover'

    @property
    def recovered(self):
        return self.recover_dir / 'assemblies'

    @property
    def recover_stamp_file(self):
        return self.recover_dir / 't2d-recover.txt'

    @property
    def rip_input_folder(self):
        return self.work / 'rip-input' / common.GAME_NAME

    def recover_stamp(self, game: Path):
        """What Rewind's output depends on: the game's code and metadata, Rewind's build, the signatures and the
        REWIND_* variables."""
        lines = [
            f'binary {file_hash(game / "GameAssembly.dll")}',
            f'metadata {file_hash(game_data(game) / METADATA)}',
            (
                common.REWIND_STAMP.read_text(encoding='utf-8') if common.REWIND_STAMP.exists() else 'no Rewind build'
            ).strip(),
            f'signatures {file_hash(common.REWIND_SIGNATURES) if common.REWIND_SIGNATURES.exists() else "Rewind own"}',
            *(f'env {line}' for line in rewind_env()),
        ]
        return hashlib.sha256('\n'.join(lines).encode()).hexdigest()

    def recover_is_current(self, game: Path):
        stamp = self.recover_stamp_file
        return stamp.exists() and stamp.read_text(encoding='utf-8').strip() == self.recover_stamp(game)

    def recover(self, game: Path):
        """Rewind's decompile of the game, assemblies only, into work/recover. Its log names the signature library
        and counts the bodies it recovered completely."""
        if not common.REWIND_EXE.exists():
            sys.exit(f'No Rewind at {common.REWIND_EXE}: run uv run tools/setup.py')
        stamp = self.recover_stamp(game)
        out = self.recover_dir
        if out.exists():
            with progress.step('Removing the last recovery'):
                shutil.rmtree(out)
        out.mkdir(parents=True)
        signatures = ['--signatures', common.REWIND_SIGNATURES] if common.REWIND_SIGNATURES.exists() else []
        if not signatures:
            log(
                f'WARNING: no {common.REWIND_SIGNATURES.name}; '
                'Rewind uses the nearest of its own libraries, which recovers less'
            )
        log_path = self.artifacts / 'rewind.log'
        started = time.time()
        progress.run(
            'Rewind: recovering the code',
            [common.REWIND_EXE, 'decompile', game, '-o', out, '--no-source', *signatures],
            log_path,
            timed=True,
            status=rewind_status,
        )
        missing = [name for name in GAME_ASSEMBLIES if not (self.recovered / f'{name}.dll').exists()]
        if missing:
            sys.exit(f'Rewind wrote no {", ".join(missing)} into {self.recovered}; see {log_path}')
        text = log_path.read_text(encoding='utf-8', errors='replace')
        for line in text.splitlines():
            if line.startswith(('runtime:', 'method bodies:', 'generic definitions:', 'note:')):
                log(f'Rewind {line.strip()}')
        self.recover_stamp_file.write_text(stamp + '\n', encoding='utf-8')
        log(
            f'Recovered {len(list(self.recovered.glob("*.dll")))} assemblies '
            f'in {time.time() - started:.0f} s ({self.recovered})'
        )

    # ------------------------------------------------------------ hooks

    def managed(self, game: Path) -> Path:
        del game
        return self.recovered

    def check_game(self, game: Path):
        if not (game / 'GameAssembly.dll').exists() or not (game_data(game) / METADATA).exists():
            sys.exit(f'{game} is not the IL2CPP build of the game (no GameAssembly.dll or {METADATA.as_posix()}).')

    def rip_input(self, game: Path) -> Path:
        """The game as a Mono build: its data files, copied (unchanged ones are left as they are), Rewind's
        assemblies in Managed/ and an empty executable. AssetRipper then reads the recovered assemblies, with
        their method bodies, instead of writing Cpp2IL's stubs."""
        if not self.recovered.exists():
            sys.exit(f'No recovered assemblies in {self.recovered}: run pipeline.py recover first')
        folder = self.rip_input_folder
        data = folder / common.GAME_DATA
        source = game_data(game)
        overlay = {Path('Managed') / dll.name: dll for dll in self.recovered.glob('*.dll')}
        excluded = {relative for relative in walk(source) if relative.parts[0] in RIP_INPUT_SKIPPED}
        with progress.step('Copying the game into the Mono layout', timed=True) as step:
            sync_tree(source, data, overlay, excluded, step=step)
        exe = folder / common.GAME_EXE
        if not exe.exists():
            exe.write_bytes(b'')
        return folder

    def rip_stamp(self, game: Path, version: str):
        """What an export depends on: the game's data files (names, sizes, dates), the recovered assemblies,
        AssetRipper's executable and the export settings."""
        exe = ASSETRIPPER
        data = game_data(game)
        files = sorted(
            p for p in data.rglob('*') if p.is_file() and p.relative_to(data).parts[0] not in RIP_INPUT_SKIPPED
        )
        lines = [f'{p.relative_to(game).as_posix()} {p.stat().st_size} {p.stat().st_mtime_ns}' for p in files]
        lines += [f'Managed/{p.name} {file_hash(p)}' for p in sorted(self.recovered.glob('*.dll'))]
        lines.append(f'{exe.name} {exe.stat().st_size} {exe.stat().st_mtime_ns}' if exe.exists() else 'no AssetRipper')
        lines.append(repr(sorted({**self.rip_settings, 'TargetVersion': self.rip_target(version)}.items())))
        return hashlib.sha256('\n'.join(lines).encode()).hexdigest()

    def check_parts(self):
        super().check_parts()
        unlisted = sorted(
            f'repairs/{path.name}'
            for path in (self.here / 'repairs').glob('*.cs')
            if path.name not in NOT_REWRITER_PARTS and f'repairs/{path.name}' not in self.rewriter_parts
        )
        if unlisted:
            sys.exit(f'sources missing from rewriter_parts: {", ".join(unlisted)}')

    def after_rewrite(self, out: Path, version, platform, code):
        log_path = self.artifacts / f'rewrite-{version}-{platform}.log'
        output = log_path.read_text(encoding='utf-8', errors='replace')
        self.code_report(output, out, rewritten_folder(version, platform), platform)
        (out / REWRITER_EXIT).write_text(f'{code}\n', encoding='utf-8')
        # A repair rule that no longer fits Rewind's output (drift, a stale rule) is never tolerated, unlike the
        # references that don't resolve yet: it would hide among them (docs/repairs.md, "Drift policy").
        repair_errors = [line for line in output.splitlines() if line.startswith('REPAIR ERROR')]
        if repair_errors:
            for line in repair_errors[:20]:
                log(line)
            sys.exit(f'{len(repair_errors)} repair errors (REPAIR ERROR lines); see {log_path} and docs/repairs.md')

    def code_report(self, output: str, out: Path, display_out: Path, platform: str):
        """The rewriter's problems and Rewind's gaps, summed up in the log and listed in CODE_REPORT."""
        lines = output.splitlines()
        problems = [line for line in lines if line.startswith(PROBLEMS)]
        gaps = [line.split(' ', 4) for line in lines if line.startswith('REWIND GAP ')]
        notes = [line for line in lines if line.startswith('REWIND NOTE ')]
        stubbed = set(self.stubbed_on.get(platform, []))
        gap_count = Counter(g[2] for g in gaps if g[2] not in stubbed)
        sites = Counter()
        for g in gaps:
            if g[2] not in stubbed:
                sites[g[2]] += int(g[4].rsplit('sites=', 1)[1])
        # "UNRESOLVED <assembly>: <what> ...": counted by assembly and what (type, member, field, verify ...).
        kinds = Counter(
            ' '.join([line.split()[1].rstrip(':'), line.split(':', 1)[1].split()[0]])
            if ':' in line
            else line.split()[0]
            for line in problems
        )
        report = [
            f'Rewritten into {display_out}: {", ".join(sorted(p.name for p in out.glob("*.dll")))}',
            '',
            f'{len(problems)} problems from the rewriter (by kind: '
            + ', '.join(f'{k} {n}' for k, n in kinds.most_common())
            + ')',
            *problems,
            '',
            'Methods with a Rewind marker left, which throw when they reach it (stubbed assemblies left out):',
            *(f'  {name}: {gap_count[name]} methods, {sites[name]} marker sites' for name in sorted(gap_count)),
            *(f'  {" ".join(g[2:])}' for g in gaps if g[2] not in stubbed),
            '',
            f'{len(notes)} methods Rewind notes as incomplete without a marker (docs/rewind-issues.md, issue 6):',
            *(f'  {line[len("REWIND NOTE ") :]}' for line in notes),
        ]
        (self.artifacts / CODE_REPORT).write_text('\n'.join(report) + '\n', encoding='utf-8')
        for kind, count in kinds.most_common():
            log(f'  {count:5} {kind}')
        for name in sorted(gap_count):
            log(f'  Rewind gaps in {name}: {gap_count[name]} methods, {sites[name]} marker sites')
        log(f'Report: {self.artifacts / CODE_REPORT}')

    def rewriter_exit(self, version: str, platform: str):
        """The last code stage's exit code (REWRITER_EXIT), or None when there is none."""
        path = rewritten_folder(version, platform) / REWRITER_EXIT
        return int(path.read_text(encoding='utf-8')) if path.exists() else None

    def assembly_overlay(self, exported: Path, game: Path, version: str, platform: str):
        """The rewritten game assemblies with T2DCompat in Assets/Plugins, validating exported plugins and allowing
        project to proceed with a warning if the rewriter left unresolved references (build checks --anyway)."""
        plugins = exported / 'Assets' / 'Plugins'
        relative = Path('Assets') / 'Plugins'
        original_meta = {dll.stem: meta_of(dll).read_bytes() for dll in plugins.glob('*.dll') if meta_of(dll).exists()}
        excluded = asset_rules.exported_plugins_excluded(exported)
        rewritten = rewritten_folder(version, platform)
        code = self.rewrite_assemblies(self.managed(game), rewritten, version, platform)
        if code:
            log(
                f'WARNING: the rewriter exited {code}: the game assemblies do not resolve against {version} yet '
                f'({self.artifacts / CODE_REPORT}). The project gets them as they are.'
            )
        if not any(rewritten.glob('*.dll')):
            sys.exit(f'The rewriter wrote no assemblies into {rewritten}; see {self.artifacts}')
        compat = self.compat_path(platform)
        overlay = {}
        for dll in [*rewritten.glob('*.dll'), compat]:
            if dll == compat:
                meta = PLUGIN_META.format(guid=self.compat_guid).encode()
            else:
                original = self.assembly_names.get(dll.stem, dll.stem)
                meta = (
                    original_meta.get(original)
                    or PLUGIN_META.format(guid=hashlib.md5(dll.stem.encode()).hexdigest()).encode()
                )
            overlay[relative / dll.name] = dll.read_bytes()
            overlay[meta_of(relative / dll.name)] = meta
        log('Plugins: ' + ', '.join(sorted(p.name for p in overlay if p.suffix == '.dll')))
        return overlay, excluded, [*rewritten.glob('*.dll'), compat]

    def link_xml(self, assemblies, platform):
        return asset_rules.link_xml(assemblies, platform)

    def time_source(self, game: Path):
        """globalgamemanagers' folder: rip-input's copy when present, else the game's own data folder."""
        rip_data = self.rip_input_folder / common.GAME_DATA
        return rip_data if (rip_data / 'globalgamemanagers').exists() else game_data(game)

    def audio_rule(self, c):
        audio_dir = str(self.here / 'audio')
        if audio_dir not in sys.path:
            sys.path.insert(0, audio_dir)
        from audio_rules import audio_overlay

        sounds = audio_overlay(c.exported)
        log(f'Sound: import settings of {len(sounds)} clips (audio/audio_rules.py)')
        return sounds

    def atlas_rule(self, c):
        from atlas.step import atlas_overlay

        raw = build_switches(c.platform, ('project',))['T2D_ATLAS_PAGES'] == 'raw'
        log('Texture pages: ' + describe_switches({'T2D_ATLAS_PAGES': 'raw' if raw else 'png'}))
        return atlas_overlay(
            c.exported,
            self.recovered / 'Assembly-CSharp.dll',
            self.work / 'atlas',
            self.artifacts / 'atlas',
            raw=raw,
            log=log,
        )

    def asset_rules(self):
        return [
            Rule('settings', lambda c: asset_rules.settings_overlay(c.exported, c.platform)),
            Rule('time', lambda c: asset_rules.time_overlay(c.exported, self.time_source(c.game))),
            Rule('lighting', lambda c: asset_rules.lighting_overlay(c.exported)),
            Rule('shader', lambda c: asset_rules.shader_overlay(c.exported)),
            Rule('audio', self.audio_rule),
            Rule('atlas', self.atlas_rule),
            link_xml_rule(self.link_xml),
        ]

    # ------------------------------------------------------------ CLI

    def parser(self):
        parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
        parser.add_argument('stage', choices=self.stages)
        parser.add_argument('--game', type=Path, default=None)
        parser.add_argument(
            '--anyway',
            action='store_true',
            help="build: run the builder even though the code stage left references that don't resolve (UnityLinker "
            'then stops at the first, after the data step)',
        )
        parser.set_defaults(
            platform='vita',
            backend='mono',
            version=self.port.target_unity,
            scenes=None,
            development=False,
            out=None,
            force=False,
            unity=False,
        )
        return parser

    def run_stage(self, args):
        started = time.time()
        if args.stage == 'recover':
            self.recover(args.game)
        elif args.stage == 'build':
            status = self.rewriter_exit(args.version, args.platform)
            if status and not args.anyway:
                sys.exit(
                    f"The code stage left references that don't resolve against {args.version} "
                    f'(rewriter exit {status}; {self.artifacts / CODE_REPORT}). UnityLinker stops at the first of '
                    'them, after the builder has written the data (about 18 minutes). Repair them first, or pass '
                    '--anyway to build the data regardless.'
                )
            self.build_editor_free(args.version)
        else:
            super().run_stage(args)
        log(f'{args.stage} took {time.time() - started:.0f} s')


PIPELINE = T2D()

if __name__ == '__main__':
    PIPELINE.main()
