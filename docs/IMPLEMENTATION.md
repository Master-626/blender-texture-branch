# Engineering notes · v0.1.0

## Scope and identity

A selection is an object **ID** or a named collection and its descendant objects, not a screen-space pick. Nodes are traced through local shader groups; a row is keyed by Blender image ID, not a filename. Names in multiple replacement subdirectories are alternatives, never silent preferences. Required UDIM numbers come from the source image, not a guess that every integer between the extrema is a tile. The reviewer sees incomplete candidates as well as valid ones. The engine refuses unsupported or ambiguous changes rather than editing a partial graph.

A review lists selected users, other scene objects with assigned image paths, direct datablock users and node paths. It is not a usage profiler: even muted or disconnected nodes may count. This first release covers stored, unpacked FILE/TILED images on supported local mesh shader materials, not linked libraries, geometry-node instancing, compositing, painted unsaved buffers or sequences. Always preview the actual current scene.

## Branch transaction

- `texture_branch/core.py`: read-only plan, candidate and original texture hashes, graph paths, frozen selection and fingerprint. `plan(scope_type, scope_name, replacement_root, overrides=None)` and `apply(plan_dict, output_path)` are available from Blender Python.
- `texture_branch/panel.py`: native viewport panel and operators. Manual ambiguity resolution triggers a fresh review; a successful operation leaves the artist's current scene alone.
- Fresh background Blender (auto-execution disabled) opens the saved source again and checks the decision, decodes replacement files and creates the new records. A copy cache per source ID prevents repeated copies when multiple selected nodes share it. Affected material slots are object-linked; a shared mesh need not be duplicated. Unchanged subtrees and outside objects keep their original links.
- The worker stages a real .blend next to the original, not in a different directory where Blender's relative paths would change meaning. Fresh destinations are committed with no-overwrite hard links. A sidecar maps the copies back to original slots and IDs; hashes bind both scene files.
- `scripts/branch.py` runs the same engine headlessly. `scripts/receipt.py` checks the pair or restores a byte-identical new sibling from a verified surviving original. It is not an inverse for arbitrary later manual edits.
- Save deliberate edits before applying. A background read must match the saved evidence; GUI sessions with unsaved data are blocked. A filesystem that cannot create the required hard links is not a supported destination. Do not use the process as a substitute for version control or backups.

## Repeat the checks

Use the official Blender 4.5.16 LTS and Python 3.11+. These commands act on the included original fixtures; they do not download scenes or execute embedded project code.

```bash
blender -b --factory-startup --disable-autoexec --threads 1 --python-exit-code 1 --python scripts/check_atlas.py
blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/make_atlas.py -- --out /new/location/atlas
python scripts/package.py --out dist/a
python scripts/package.py --out dist/b
python scripts/accept_cli.py --blender /path/to/blender --dist dist/a
```

The source kit includes an explicit member list. Each build fixes archive ordering/timestamps and normalizes text line endings while preserving the fixture and media bytes. Compare SHA256SUMS.txt between builds. Generating the .blend anew demonstrates semantic reproducibility (IDs, groups, users, tiles, paths); Blender serialization and screen recording are not promised byte-identical across sessions or operating systems. Repacking the released, frozen inputs is deterministic.

The Atlas test reads actual datablock pointers after reopening the two files and checks the protected twin against the original, the selected graph against the candidate and original/texture SHA-256s after every run. It includes incomplete UDIM, corrupt image bytes, stale plans, no overwrite, and the second run on an already-applied scene. The packaged CLI test validates the installed extension and the byte-exact recovery path.
