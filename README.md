# Blender Texture Branch

**Give one asset a different finish without changing its twin.** [中文说明](README.zh-CN.md) · [Project home](https://master-626.github.io/blender-texture-branch/) · [Download the extension and Atlas demo](https://github.com/Master-626/blender-texture-branch/releases/tag/v0.1.0)

![Texture Branch — the actual Blender review of an original Atlas scene](docs/media/cover.png)

Texture Branch is a local Blender extension for giving one object or collection a different set of textures while protecting other assets that share its materials. It shows who else uses each image, asks you to resolve ambiguous suppliers, copies the affected shader chains, then writes **a new sibling `.blend`** and a `.branch.json` receipt. The open original stays open and unchanged.

Use it when a client or supplier gives you another folder of identically named textures and only part of the scene should switch. The review records your choice, the affected objects and the copies needed to isolate them.

## Requirements

| Task | Requirements |
| --- | --- |
| Review and branch a scene | Blender 4.5 LTS; the existing release acceptance targets 4.5.16 |
| Verify a receipt or recover the original bytes | Python 3.11+; no Blender or third-party Python packages |
| Run the pure-Python checks | Python 3.11+ and the tools in `requirements-dev.txt` |

Branching and recovery require a writable sibling directory on a filesystem that supports hard links. Texture files stay external, so retain the original and replacement directories when moving the scene.

## Try the Blender workflow

1. Install **Blender 4.5 LTS** (validated on 4.5.16). In **Preferences → Get Extensions → menu → Install from Disk**, choose the released `texture_branch-0.1.0.zip`; enable Texture Branch. Do not install the source or fixture ZIP as an extension.
2. Extract **atlas-fixture-0.1.0.zip** into a writable folder, retaining its directory structure. Open `atlas/source.blend`. In the 3D viewport press **N**, then choose **Texture Branch**.
3. Select the **Atlas Vessel** object. Choose `//replacement/review` as the replacement folder and run **Review textures**. The same `BaseColor.png` exists in two supplier folders. Compare candidates, inspect **Museum Twin** as another user, then choose one explicitly.
4. Write to a new sibling, e.g. `//atlas-client.blend`. Open it and examine the vessel and twin. The vessel uses the reviewed candidate; the twin still resolves to the original texture. The mesh can stay shared because the affected material assignment is object-linked.
5. Try a **collection** review for **Expedition Assets** with the same review folder. The beacon uses tiles 1001 and 1002; one is absent. No partial switch is committed. Review again with `//replacement/ready` to obtain the complete set.

[Watch the actual Blender session](https://master-626.github.io/blender-texture-branch/media/walkthrough.mp4) · [Inspect the review screenshot](docs/media/review.png) · [Recovery and reverse mapping](docs/RECOVERY.md). The homepage is a static guide, not a browser renderer. The extension reads local files; it does not require an account.

## Use the same engine in the background

Run these from the extracted **source kit** with `blender` on PATH and Python 3.11+ for the receipt helper. Use your own writable copy of `examples/atlas`. Output paths are new, never overwrite. Put `--disable-autoexec` **before** opening the scene.

```bash
blender -b --factory-startup --disable-autoexec examples/atlas/source.blend --python-exit-code 1 --python scripts/branch.py -- plan --scope OBJECT --name "Atlas Vessel" --root examples/atlas/replacement/ready --out review.json
blender -b --factory-startup --disable-autoexec examples/atlas/source.blend --python-exit-code 1 --python scripts/branch.py -- apply --plan review.json --out examples/atlas/atlas-client.blend
python scripts/receipt.py examples/atlas/atlas-client.branch.json
python scripts/receipt.py examples/atlas/atlas-client.branch.json --restore-as examples/atlas/restored.blend
```

Use `--scope COLLECTION` for a recursive collection. To resolve a duplicate in headless mode, pass `--choices choices.json` to **plan**: a JSON object mapping each Blender image *datablock name* to the **exact absolute candidate path printed in the review**. For tiled images it is a `<UDIM>` pattern, not one guessed tile file. A blocked plan still writes its diagnostic JSON and exits nonzero. Re-plan into a fresh file after choosing or correcting files. Plans are local: do not publish real project paths without reviewing them.

## Verify receipts without Blender

`scripts/receipt.py` checks that the receipt names two regular sibling `.blend` files and that both SHA-256 hashes match. Receipts must be JSON objects with integer `schema: 1`; duplicate JSON keys and other schema versions are rejected. Verification checks the scene bytes, not the availability or content of external textures.

For scripts, add `--json` to print one JSON object instead of the normal text:

```bash
python scripts/receipt.py examples/atlas/atlas-client.branch.json --json
python scripts/receipt.py examples/atlas/atlas-client.branch.json --restore-as examples/atlas/restored.blend --json
```

The result contains `schema`, `verified`, `source`, `source_sha256`, `output`, `output_sha256`, and `restored_as`. Filenames are sibling names, and `restored_as` is `null` unless recovery succeeded. Successful commands exit `0`; invalid receipts, changed files and recovery failures exit `1`, report the error on stderr, and emit no success JSON. Argument errors use argparse's exit code `2`. Omitting `--json` preserves the human-readable output.

Recovery verifies both scene files, then copies the surviving original byte for byte to a **new** sibling. It cannot recreate a missing original or missing textures, and a checksum is not a signature. See [Recovery and reverse mapping](docs/RECOVERY.md) for the handoff and recovery rules.

## What is guaranteed, and what is not

- Reads a saved Blender scene, not GLB or a live unsaved edit. Covers local mesh material slots, Image/Environment Texture nodes, and nested shader groups. Impact counts are conservative: assigned but disconnected nodes may still be listed. This is a datablock audit, not a shader-render prediction.
- Ambiguous basenames, unreachable originals, incomplete UDIM sets, unsupported sources and unsafe local/linked contexts block rather than guessing. No LOD generation, PBR node synthesis, image resampling, color matching or library override authoring.
- Only changed binding paths are copied, with sharing preserved within the selected branch. The original image files are never overwritten. File contents, reviewed graph and root are rechecked before committing. File paths are external; ship the textures with the scene.
- Output and sidecar are created without clobbering. The receipt maps original/copy image, material, group and slot identities, file paths and hashes. Recovery uses the surviving original and original textures; it is **not** a promise to recreate a lost original.
- Data is local and the project does not enable code in arbitrary .blend files. Use the supplied original test scene or assets you trust.

## Development checks (no Blender)

From the repository root, use Python 3.11+:

```bash
python -m venv .venv
# Linux/macOS:
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m ruff check .
.venv/bin/python -m pytest -q
```

On Windows, replace `.venv/bin/python` with `.venv\Scripts\python.exe`. Ruff and pytest are development tools only; the extension and receipt helper gain no runtime dependencies. Once these tools are installed, the checks run offline.

The suite exercises receipt verification/recovery and JSON output, plan fingerprints and stale-review checks, safe candidate/UDIM selection, CLI JSON loading and no-overwrite behavior, and reproducible release packaging. It uses temporary synthetic files and small `bpy` stand-ins; it does not install or invoke Blender. Real symlink tests skip with a stated reason only when the host cannot create symlinks, while ordinary validation and candidate-inventory tests still run.

`.github/workflows/ci.yml` runs `ruff check .` and pytest on Python 3.11 on Linux and Windows for pushes and pull requests. Ruff checks syntax and Pyflakes correctness across all Python files; pytest failures are not suppressed. The existing Blender release-acceptance workflow remains separate and unchanged. These unit tests do not validate Blender rendering, RNA registration or actual `.blend` serialization; the existing [Blender acceptance instructions](docs/IMPLEMENTATION.md) cover those operations.

The release packager uses `release-files.txt`. Keep that list sorted and include new source/test/configuration files. Building complete release kits also requires the listed fixture textures and media; a checkout with those assets omitted can still run the pure-Python checks.

## How this differs

The [original batch relinking question](https://blender.stackexchange.com/questions/324462/batch-relink-replace-textures-from-different-directory) illustrates same-name textures from different directories. [Texture Pipeline Studio](https://extensions.blender.org/add-ons/texture-pipeline-studio/) focuses on assigning organized PBR maps and switching texture LODs. This tool instead records a **scope-specific decision, its other users, the isolation copies and the return path**.

[How it works and how to rebuild](docs/IMPLEMENTATION.md) · [Source and fixture licensing](LICENSE-ASSETS.md) · [GPL-3.0-or-later](LICENSE). Initial release: 0.1.0.
