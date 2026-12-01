# Blender Texture Branch

**Give one asset a different finish without changing its twin.** [中文说明](README.zh-CN.md) · [Project home](https://master-626.github.io/blender-texture-branch/) · [Download the extension and Atlas demo](https://github.com/Master-626/blender-texture-branch/releases/tag/v0.1.0)

![Texture Branch — the actual Blender review of an original Atlas scene](docs/media/cover.png)

Artists delivering a lightweight or client-specific version often receive another directory of identically named textures. Replacing every matching path is not the same thing as replacing only the selected asset. Texture Branch shows who else uses the images, asks you to resolve ambiguous suppliers, copies the affected shader chains, then writes **a new sibling .blend** and its reverse map. The open original stays open and unchanged.

### Try the real Blender workflow

1. Install **Blender 4.5 LTS** (validated on 4.5.16). In **Preferences → Get Extensions → menu → Install from Disk**, choose the released `texture_branch-0.1.0.zip`; enable Texture Branch. Do not install the source or fixture ZIP as an extension.
2. Extract **atlas-fixture-0.1.0.zip** into a writable folder, retaining its directory structure. Open `atlas/source.blend`. In the 3D viewport press **N**, then choose **Texture Branch**.
3. Select the **Atlas Vessel** object. Choose `//replacement/review` as the replacement folder and run **Review textures**. The same `BaseColor.png` exists in two supplier folders. Compare candidates, inspect **Museum Twin** as another user, then choose one explicitly.
4. Write to a new sibling, e.g. `//atlas-client.blend`. Open it and examine the vessel and twin. The vessel uses the reviewed candidate; the twin still resolves to the original texture. The mesh can stay shared because the affected material assignment is object-linked.
5. Try a **collection** review for **Expedition Assets** with the same review folder. The beacon uses tiles 1001 and 1002; one is absent. No partial switch is committed. Review again with `//replacement/ready` to obtain the complete set.

[Watch the actual Blender session](https://master-626.github.io/blender-texture-branch/media/walkthrough.mp4) · [Inspect the review screenshot](docs/media/review.png) · [Recovery and reverse mapping](docs/RECOVERY.md). The homepage is a static guide, not a browser renderer. The extension reads local files; it does not require an account.

### Use the same engine in the background

Run these from the extracted **source kit** with `blender` on PATH and Python 3.11+ for the receipt helper. Use your own writable copy of `examples/atlas`. Output paths are new, never overwrite. Put `--disable-autoexec` **before** opening the scene.

```bash
blender -b --factory-startup --disable-autoexec examples/atlas/source.blend --python-exit-code 1 --python scripts/branch.py -- plan --scope OBJECT --name "Atlas Vessel" --root examples/atlas/replacement/ready --out review.json
blender -b --factory-startup --disable-autoexec examples/atlas/source.blend --python-exit-code 1 --python scripts/branch.py -- apply --plan review.json --out examples/atlas/atlas-client.blend
python scripts/receipt.py examples/atlas/atlas-client.branch.json
python scripts/receipt.py examples/atlas/atlas-client.branch.json --restore-as examples/atlas/restored.blend
```

Use `--scope COLLECTION` for a recursive collection. To resolve a duplicate in headless mode, pass `--choices choices.json` to **plan**: a JSON object mapping each Blender image *datablock name* to the **exact absolute candidate path printed in the review**. For tiled images it is a `<UDIM>` pattern, not one guessed tile file. A blocked plan still writes its diagnostic JSON and exits nonzero. Re-plan into a fresh file after choosing or correcting files. Plans are local: do not publish real project paths without reviewing them.

### What is guaranteed, and what is not

- Reads a saved Blender scene, not GLB or a live unsaved edit. Covers local mesh material slots, Image/Environment Texture nodes, and nested shader groups. Impact counts are conservative: assigned but disconnected nodes may still be listed. This is a datablock audit, not a shader-render prediction.
- Ambiguous basenames, unreachable originals, incomplete UDIM sets, unsupported sources and unsafe local/linked contexts block rather than guessing. No LOD generation, PBR node synthesis, image resampling, color matching or library override authoring.
- Only changed binding paths are copied, with sharing preserved within the selected branch. The original image files are never overwritten. File contents, reviewed graph and root are rechecked before committing. File paths are external; ship the textures with the scene.
- Output and sidecar are created without clobbering. The receipt maps original/copy image, material, group and slot identities, file paths and hashes. Recovery uses the surviving original and original textures; it is **not** a promise to recreate a lost original.
- Data is local and the project does not enable code in arbitrary .blend files. Use the supplied original test scene or assets you trust.

### How this differs

The [original batch relinking question](https://blender.stackexchange.com/questions/324462/batch-relink-replace-textures-from-different-directory) illustrates same-name textures from different directories. [Texture Pipeline Studio](https://extensions.blender.org/add-ons/texture-pipeline-studio/) focuses on assigning organized PBR maps and switching texture LODs. This tool instead records a **scope-specific decision, its other users, the isolation copies and the return path**.

[How it works and how to rebuild](docs/IMPLEMENTATION.md) · [Source and fixture licensing](LICENSE-ASSETS.md) · [GPL-3.0-or-later](LICENSE). Initial release: 0.1.0.
