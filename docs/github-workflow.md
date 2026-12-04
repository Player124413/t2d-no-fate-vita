# Restore from a game ZIP with GitHub Actions

The **Restore project from game ZIP** workflow accepts a direct HTTPS URL to a ZIP of your own Windows copy of Terminator 2D: NO FATE. It downloads and validates the archive, finds the game's IL2CPP files even when they are inside a nested folder, runs the existing recovery/build pipeline, and uploads the project, VPK and build logs as a short-lived workflow artifact.

## Important: private repository only

The restored project and VPK contain the game's original assets. GitHub artifacts from a public repository may be visible to everyone, so this workflow deliberately fails for public repositories. Run it from a **private repository or private fork**. Do not paste credentials or a signed/private URL into the workflow input: workflow inputs can be visible to people with access to the repository's Actions runs. Use a direct HTTPS link that the runner can download without credentials.

## Run it

1. Make a private fork/copy of this repository and enable GitHub Actions in it.
2. In **Actions**, select **Restore project from game ZIP**, then **Run workflow**.
3. Paste the direct HTTPS download URL for a ZIP of the Windows game directory and start the run. The ZIP must contain `GameAssembly.dll` and `Terminator 2D NO FATE_Data/il2cpp_data/Metadata/global-metadata.dat` in the same game folder; an extra top-level folder is fine.
4. When the run succeeds, open its **Summary** and download the `t2d-no-fate-vita-restored` artifact. It contains `work/t2d-2018.2.19f1-vita/`, the Vita VPK, and diagnostic logs. Artifacts expire after three days.

The runner is Windows x64 because this repository's setup and Vita build tools are Windows-only. The workflow has a six-hour timeout; first runs download and build the toolchain and can take substantially longer than a local rerun.

## Unity version: source versus output

The game's source build is Unity **6000.0.60f1**. This repository's recovery rules are written for that source version, and the workflow recovers its IL2CPP assemblies. The resulting project is intentionally converted to Unity **2018.2.19f1** for the PS Vita port; 2018.2 is the target configured in `port.toml` because that is the last Unity version with a Vita build module. This workflow does **not** produce a Unity 6000 project. It does not install or run the Unity editor.

The workflow never commits or publishes game files to a release. The project is available only as a short-lived Actions artifact in the private repository.
