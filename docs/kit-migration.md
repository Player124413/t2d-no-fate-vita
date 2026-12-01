## Terminator 2D: NO FATE (t2d-no-fate-vita)

### port.toml

```toml
[game]
name = "Terminator 2D: NO FATE"
slug = "t2d"
exe = "Terminator 2D NO FATE.exe"
steam_folder = "Terminator 2D NO FATE"
steam_app_id = "1718460"
env_prefix = "T2D"
source_unity = "6000.0.60f1"
# no gog_folder: there is no GOG release

[target]
unity = "2018.2.19f1"

[assets]
prefix = "T2D"
game_assembly = "Recovered.T2D"

[builder]
content_id = "IV0000-TNOF00001_00-T2DNOFATEVITA000"
short_title = "T2D NO FATE"
build_guid_seed = "t2d-no-fate-vita"
incomplete_marker = true
build_lock = true
hooks = "tools/builder/port_hooks.py"

[downgrade]
# compat_name: T2DCompat from [assets] prefix (the slug's default would be T2dCompat)

[vita]
title_id = "TNOF00001"
data_folder = "T2DNoFate"
test_saves = true
host_fallbacks = ["BUTCHER_VITA_HOST", "HUNT_VITA_HOST", "CROW_VITA_HOST", "DRIFTER_VITA_HOST"]

[setup]
targets = ["vita"]
module = "setup_steps"

[paths]
# the defaults

[doctor]
game_code_file = "GameAssembly.dll"
first_build_gb = { vita = 6 }
rebuild_gb = { vita = 3 }
module = "doctor_checks"

[doctor.game_code]
"2d7f522d1035eb181dc4161b20b8ce5c822805f8217f0b6826e0802907892c8c" = "Steam build 24040403"

[livearea]
module = "livearea"
```

### pyproject.toml

`vitakit` is pinned to the published kit repository in `[tool.uv.sources]`:

```toml
[tool.uv.sources]
vitakit = { git = "https://github.com/xob0t/vita-port-kit", rev = "59ac8d784e1dab85876b0cf9f699247646ab3952" }
```

To test against a local checkout of `vita-port-kit` without changing the pin, pass `--with-editable <kit-path>` to `uv run`.
Kit-only dependencies (`pycryptodome`, `pyelftools`, `pyyaml`, `quicktex`, `rich`, `soundfile`, `truststore`) come through `vitakit`; the port's `pyproject.toml` keeps `dnfile`, `lz4`, `numpy`, `pillow` and pinned `unitypy==1.25.3` directly alongside `vitakit`.

### Release ZIP version

`VERSION` (`$Format:%(describe:tags=true,match=v[0-9]*)$`) with `VERSION export-subst` in `.gitattributes` records the release tag when `.github/workflows/release.yml` builds the release ZIP with `git archive`, so `vitakit.version` derives `APP_VER` even outside a git checkout.

### Shims and modules

- The kit's lock, vita, drive and progress are T2D NO FATE's: those files become kit imports (shims for `lock.py`, `vita.py`, `drive.py`; `progress.py` deleted) with no change in behaviour beyond the names.
- The shared `vita-device` console lock moved from `~/.t3/vita-device.lock` to `%LOCALAPPDATA%\vita-port-kit\vita-device.lock` (`VITA_DEVICE_LOCK` overrides it).
- `port.toml [vita] host_fallbacks` preserves the earlier-port console host fallbacks (`BUTCHER_VITA_HOST`, `HUNT_VITA_HOST`, `CROW_VITA_HOST`, `DRIFTER_VITA_HOST`) after `T2D_VITA_HOST` and `VITA_HOST`.
- Shims for `tools/setup.py`, `build.py`; `doctor.py`, `winapi.py` deleted; `livearea.py` stays as the `[livearea] module`.
- `[doctor] python_modules` uses `vitakit`'s default now that PyAV is no longer in the kit's default list.

### tools/downgrade: C#, C, patches and scripts

Counts: 5 deleted (a), 1 deleted with a define or opt-in (b), 84 kept (c), 1 split (d).

- Deleted, the kit's rendered copy replaces it: `Compat2018.cs`, `LoadCheck.cs`, `StubAssembly.cs`, `rewriter/Runtime.cs`, `rewriter/Stack.cs`.
- Deleted, and the pipeline passes something instead:
  - `rewriter/Redirect.cs`: compiled with `VITAKIT_OBSOLETE_AS_MISSING`
- Kept: `Unity6Shims.cs`, `atlas/check/RuleCheck.cs`, `atlas/compat/Atlas.cs`, `atlas/rewriter/AtlasPatches.cs`, `atlas/scenes.json`, `audio/check/AudioCheck.cs`, `audio/compat/SoundLoads.cs`, `audio/importer-reference/ImporterReference.cs`, `audio/rewriter/AudioPatches.cs`, `audio/vita-audio-test/README.md`, `audio/vita-audio-test/unity/AudioTest.cs`, `audio/vita-audio-test/unity/AudioTestBuild.cs`, `audio/vita-audio-test/unity/link.xml`, `compat/.gitkeep`, `compat/Display.cs`, `compat/Flags.cs`, `compat/FreeMemory.cs`, `compat/Gc.cs` (its own: divisor 1 and a collection at each App's Enter), `compat/InControl.cs`, `compat/Keys.cs`, `compat/Log.cs`, `compat/Pad.cs`, `compat/Probe.cs`, `compat/Saves.cs`, `compat/Sounds.cs`, `compat/Steamworks.cs`, `compat/Store.cs`, `compat/TextMemo.cs`, `compat/Trace.cs`, `compat/Window.cs`, `compat/check/Harness.cs`, `compat/check/Inventory.cs`, `compat/check/PlatformCheck.cs`, `compat/check/Rules.cs`, `compat/check/build.sh`, `compat/check/compile.sh`, `compat/rewriter/PlatformPasses.cs`, `compat/rewriter/PlatformRules.cs`, `foldback/Bindings.cs`, `foldback/ClassLibrary.cs`, `foldback/Foldback.cs`, `foldback/README.md`, `repairs/Edit.cs`, `repairs/Engine.cs`, `repairs/Expr.cs`, `repairs/IL.cs`, `repairs/KnownBits.cs`, `repairs/Patterns.cs`, `repairs/RepairsMain.cs`, `repairs/RewriterHook.cs`, `repairs/Support.cs`, `repairs/build.sh`, `repairs/rules/Barriers.cs`, `repairs/rules/Bosses.cs`, `repairs/rules/Calls.cs`, `repairs/rules/ControlsExplanation.cs`, `repairs/rules/EndScreen.cs`, `repairs/rules/HaxeRuntime.cs`, `repairs/rules/Highscores.cs`, `repairs/rules/Inlined.cs`, `repairs/rules/Invokers.cs`, `repairs/rules/Levels.cs`, `repairs/rules/Menus.cs`, `repairs/rules/MissingArgs.cs`, `repairs/rules/OneCharStrings.cs`, `repairs/rules/Saves.cs`, `repairs/rules/Scripts.cs`, `repairs/rules/UntypedFields.cs`, `rewriter/GapTyping.cs`, `rewriter/MenuCursor.cs`, `rewriter/MenuStrings.cs`, `rewriter/RewindGaps.cs`, `rewriter/SplitMethods.cs`, `rewriter/Trace.cs`, `shaders/.gitkeep`, `shaders/CRTShader.shader`, `shaders/ColorTransformShader.shader`, `shaders/NormalShader.shader`, `shaders/test/unity/ShaderTest.cs`, `shaders/test/unity/ShaderTestBuild.cs`, `spritebatch/check/ProbeStub.cs`, `spritebatch/check/SpriteCheck.cs`, `spritebatch/compat/SpriteBatch.cs`, `spritebatch/rewriter/SpriteBatchPatches.cs`.
- Split, the kit's file plus the port's remainder at the same path:
  - `DowngradeAssemblies.cs`: kit `DowngradeAssemblies.cs`, remainder [`DowngradeAssemblies.cs`](../tools/downgrade/DowngradeAssemblies.cs)
- StubAssembly and LoadCheck compile from the kit's files (`source()`), with no defines.

### tools/builder

- Deletes all of `tools/builder` (60 files).
- Hooks: `finish` and `package` (the file above); the lock is `vitakit.downgrade.lock` (its own lock.py, in the kit).
- `tools/downgrade/audio/importer-reference/fit_resampler.py` writes to `--out` (defaulting to `work/audio-importer-reference/audio_kernel.py`); `vita-port-kit` owns `src/vitakit/builder/audio_kernel.py`, so a new fit is copied into the kit.
- `check_textures --pages` and the reference's atlas cases still read `tools/downgrade/atlas/repack.py` from the port.

### Pipeline subclass

```python
class T2D(Pipeline):
    compat_parts = [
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
    rewriter_parts = [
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
    kit_editor_scripts = []  # no editor scripts in its project, as today
    stages = ['recover', 'rip', 'code', 'project', 'build', 'package']

    def run_stage(self, args): ...  # recover, the --anyway check
    def managed(self, game): ...  # Rewind's work/recover/assemblies
    def check_game(self, game): ...  # an IL2CPP build
    def rip_input(self, game): ...  # work/rip-input
    def parser(self): ...  # the PS Vita player only: no --platform
```

### Stays in the port

- Stays in the port: Rewind (common's `REWIND_*`, `DOTNET10`, setup's `foreign_rewind`, the doctor's `check_git`, `check_rewind`, `check_signatures`: in `doctor_checks.py` and `setup_steps.py`), the atlas, audio and spritebatch rules, `tools/assess`; `.NET 10` and Unity 6's files stay in its `tools/external` (not shared).

### What behaves differently

- The builder: fixes made in other ports' copies (as Huntdown's, but for those T2D made itself); the code module's progress keeps T2D's IL2CPP note and timed steps through the kit's progress module.
- `VITAKIT_OBSOLETE_AS_MISSING` keeps its rewriter's handling of members marked obsolete "(UnityUpgradable)".

