using System;
using System.Collections.Generic;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

// Terminator 2D: NO FATE's part of the assembly rewriter, with vita-port-kit's DowngradeAssemblies.cs (which has Main, Rewrite and
// Verify, and says what each hook is for): the tables' additions and every pass, in the order they run.
partial class DowngradeAssemblies
{
    static partial void PortTables()
    {
        // Redirect rules kept from the earlier ports that this game's code may not need: it has no BinaryFormatter and
        // no Type.GetType call (Haxe's Type.resolveClass came back inlined), and its fullscreen and cursor calls go
        // through UnityMain alone; T2DCompat Saves (the platform layer) has Now and UtcNow, but the game's code never
        // reads the clock.
        OptionalRules.Add("Type.GetType");
        OptionalRules.Add("Screen fullscreen and resolution");
        OptionalRules.Add("DateTime.Now");
        // Passes that may change nothing in every assembly: rules for native callbacks and reimplemented
        // interfaces cost nothing to keep, and ListRewindGaps finds nothing once every gap is repaired.
        // AtlasDraws (R5) finds nothing once the sprite batch's R8 has taken both draw methods (docs/drawing.md).
        foreach (string name in new[] { "MarkNativeCallbacks", "ReimplementedInterfaces", "ListRewindGaps", "TypeGapValues", "AtlasDraws", "SplitLongMethods" })
            QuietOptionalPasses.Add(name);
    }

    static partial void PortPasses(List<Pass> passes)
    {
        passes.Add(new Pass("redirect", Scope.All, RedirectMembers));
        passes.Add(new Pass("redirect", Scope.All, MarkNativeCallbacks));
        // Runtime.cs
        passes.Add(new Pass("runtime", Scope.All, ReimplementedInterfaces));
        // spritebatch/rewriter/SpriteBatchPatches.cs: the batched sprite renderer (docs/drawing.md), R8, R7, R9, R10.
        // Before the gap passes, as R7 and R8 replace bodies that have gaps (TypeGapValues needn't type what R8 throws
        // away, and R8 checks the old body's draws), and before the atlas passes (AtlasDraws skips R8's).
        passes.Add(new Pass("spritebatch", Scope.Game, SpriteBatchDraws));
        passes.Add(new Pass("spritebatch", Scope.Game, SpriteBatchMeshes));
        passes.Add(new Pass("spritebatch", Scope.Game, SpriteBatchFlush));
        passes.Add(new Pass("spritebatch", Scope.Game, SpriteBatchFilters));
        // GapTyping.cs: well-typed stand-ins for values of the wrong kind left in gap methods, before they are counted.
        passes.Add(new Pass("rewind", Scope.Game, TypeGapValues));
        // RewindGaps.cs: counts, changes nothing.
        passes.Add(new Pass("rewind", Scope.All, ListRewindGaps));
        // atlas/rewriter/AtlasPatches.cs: the texture pages (docs/textures.md), R1 to R6.
        passes.Add(new Pass("atlas", Scope.Game, AtlasTables));
        passes.Add(new Pass("atlas", Scope.Game, AtlasSplash));
        passes.Add(new Pass("atlas", Scope.Game, AtlasPackLoads));
        passes.Add(new Pass("atlas", Scope.Game, AtlasDraws));
        passes.Add(new Pass("atlas", Scope.Game, AtlasSceneHooks));
        // audio/rewriter/AudioPatches.cs: the sounds load in the background (docs/audio.md), A1 to A3.
        passes.Add(new Pass("audio", Scope.Game, AudioStartupLoads));
        passes.Add(new Pass("audio", Scope.Game, AudioClipLoads));
        passes.Add(new Pass("audio", Scope.Game, AudioDeferredClips));
        // rewriter/MenuCursor.cs: Menu.moveCursor's grid search stops at its first hit (docs/drawing.md), M1. Before Trace,
        // which changes the bodies M1 pins by hash.
        passes.Add(new Pass("menus", Scope.Game, MenuCursorSearch));
        // rewriter/MenuStrings.cs: the high score table keeps its strings (Utils.getTimeString, M2; HighscoreTable.draw, M3).
        passes.Add(new Pass("menus", Scope.Game, MenuTimeStrings));
        passes.Add(new Pass("menus", Scope.Game, MenuHighscoreStrings));
        // rewriter/Trace.cs: a diagnostic build's method trail (T2D_TRACE=1), after the passes that change bodies.
        passes.Add(new Pass("diagnostics", Scope.Game, TraceMethods, "T2D_TRACE"));
        // SplitMethods.cs: last, so every pass above sees whole methods; cuts what psp2snc -O3 can't compile.
        passes.Add(new Pass("size", Scope.Game, SplitLongMethods));
    }

    static partial void PortCursorCalls(List<string> calls)
    {
        calls.Add("set_lockState");
    }

    // Passes that check a body as the repair rules leave it (M1 pins Menu.moveCursor's hash after UntypedFields.cs
    // retypes it): skipped when T2D_REPAIRS=0 leaves the repairs out, so that diagnostic build runs to its end rather
    // than stopping at a hash it can't have; a normal build still checks the hash.
    static readonly HashSet<string> RepairedBodyPasses = new HashSet<string> { "MenuCursorSearch" };

    static partial void PortSkipPass(Pass pass, ref bool skip)
    {
        if (RepairedBodyPasses.Contains(pass.Name) && Environment.GetEnvironmentVariable("T2D_REPAIRS") == "0")
        {
            Console.WriteLine("pass " + pass.Name + " skipped: T2D_REPAIRS=0, and it pins a body the repairs change");
            skip = true;
        }
    }

    // The repair engine (repairs/RewriterHook.cs), first: its rules key Rewind's own names and hash the IL as
    // Rewind wrote it, before the rename and every other pass.
    static partial void PortBeforeRename(AssemblyDefinition assembly, ref string suffix)
    {
        suffix = RepairRewindGaps(assembly) + suffix;
    }

    static partial void PortBeforeRetarget(ModuleDefinition module, ref string prefix, ref string suffix)
    {
        // The platform layer (compat/rewriter/PlatformPasses.cs), before the retargeting: its rules name the game's
        // calls into Steamworks by their own names, and take them out before Steamworks' types go to T2DCompat.
        int platform = IsGameAssembly(module) ? PlatformPatches(module) : 0;
        Count("pass PlatformPatches", platform);
        prefix = "platform=" + platform + " " + prefix;
        // The fold-back passes (foldback/), before the retargeting too: they read the Unity 6 names of the engine's and
        // class libraries' internals that IL2CPP inlined, and bring them back to 2018.2's API. They don't touch what
        // the atlas passes match, so those (in Passes, after the retargeting) see the same code.
        suffix += FoldBack(module);
    }
}
