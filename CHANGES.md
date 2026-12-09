# Maintenance change set

Focused on safe texture candidate selection, output-path handling, and receipt
verification. No new runtime dependencies, binary changes, file deletions, or
changes to the extension's receipt format or ordinary console output.

## Fixes and failing cases

1. **A required UDIM tile could bypass the safe inventory.** Place a regular
   `Inlay.1001.png` in the replacement directory and make required tile
   `Inlay.1003.png` a symlink to a file outside it. The inventory excluded the
   link, but the original candidate check followed it with `is_file()` and
   reported `READY`. Every required tile must now be in the safe inventory;
   this case reports `INCOMPLETE_UDIM` with no replacement hashes. Both an
   actual-symlink regression and a portable inventory-exclusion regression
   cover the fix.
2. **The CLI bypassed the existing output-symlink guard.** Pass `apply --out
   requested.blend` when that name is a dangling symlink to
   `unrequested.blend`. Resolving the path in the CLI hid the symlink from
   `core.apply()` and allowed the request to reach the worker under the target
   name. The CLI now preserves the final path component with `absolute()`;
   the existing guard rejects the request before any worker starts.
3. **Ambiguous receipt JSON was accepted.** A receipt with an incorrect
   `output_sha256` followed by a duplicate key containing the correct digest
   verified successfully because the parser retained the final value.
   Duplicate keys, including nested keys, are now rejected before verification
   or recovery. The same regression also covers `source_sha256`.
4. **Receipt schema was ignored.** A receipt with matching scene hashes and
   `"schema": 2` or `"schema": true` previously printed a successful
   verification. The verifier now requires a JSON object with integer schema
   `1`. Generated v1 receipts remain compatible; missing or unsupported
   versions and wrong types fail with a clear error and exit code `1`.

The two core/CLI regressions were run against the original implementation:
three tests failed before the fixes and passed afterward. The malformed receipt
cases were also reproduced with the original standalone CLI, which exited `0`;
the updated CLI rejects them before creating any recovery file.

## Small feature: JSON verification output

```bash
python scripts/receipt.py path/to/client.branch.json --json
python scripts/receipt.py path/to/client.branch.json --restore-as path/to/restored.blend --json
```

On success, `--json` emits one object containing `schema`, `verified`, `source`,
`source_sha256`, `output`, `output_sha256`, and `restored_as`. The latter is
`null` for verification alone or the recovered sibling filename. The original
text output is unchanged when the flag is omitted. Errors still go to stderr
with a nonzero exit status and no success JSON.

## Validation

Run from the repository root in a Python 3.11+ virtual environment:

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pytest -q
```

Local results on **Python 3.11.18**: Ruff passed; **77 tests passed**, with no
skips. Tests run offline after installing the development tools and never
install, import, or invoke real Blender. Receipt tests use the actual standalone
CLI; planner and branch CLI tests provide explicitly scoped `bpy` stand-ins.
Package tests build synthetic source, extension and fixture kits twice, check
member routing, verify independent SHA-256 sums, and compare archive bytes.
Recovery tests also check unchanged inputs, no overwrite, and staging cleanup
when copying or publication fails.

The new CI runs the same gates on Python 3.11 on Ubuntu and Windows for pushes,
pull requests and manual dispatch. The existing Blender release-acceptance
workflow and pinned checkout action are retained. Ruff selects syntax and
Pyflakes correctness rules across the whole repository, avoiding a formatting
rewrite of existing Blender scripts. No failure is converted to success.

Actual Windows and Blender integration runs were not performed locally. Real
symlink tests explicitly skip only when the host cannot create symlinks. The
portable UDIM inventory-exclusion test still runs. The upload omits fixture
textures and documentation media, so full release kits were not rebuilt from
the uploaded tree; their manifest entries are preserved for the complete repo.

## Changed and new files

| File | Reason |
| --- | --- |
| `.github/workflows/ci.yml` | Add Python 3.11 Ruff and pytest gates on Ubuntu/Windows without Blender. |
| `.gitignore` | Ignore the documented local virtual environment and Ruff cache. |
| `CHANGES.md` | Record reproductions, the feature, validation and the complete file list. |
| `README.md` | Clarify purpose, requirements, workflow, receipt JSON output and development checks; preserve existing links and media references. |
| `README.zh-CN.md` | Refresh the Chinese overview and keep usage, feature and check instructions consistent. |
| `pyproject.toml` | Configure whole-repository Ruff correctness checks and pure-Python pytest discovery. |
| `release-files.txt` | Include the new documentation, CI, development configuration and tests in source kits. |
| `requirements-dev.txt` | Declare the tested Ruff/pytest versions as development-only dependencies. |
| `scripts/branch.py` | Preserve output symlinks for the existing no-overwrite guard. |
| `scripts/encode_capture.py` | Remove an unused `tempfile` import for the new Ruff gate. |
| `scripts/receipt.py` | Validate receipt JSON/schema and add optional JSON success output. |
| `scripts/record_native.py` | Remove an unused `mathutils.Vector` import for the new Ruff gate. |
| `tests/test_branch.py` | Test JSON parsing, CLI diagnostics, choices, existing files and output symlink rejection. |
| `tests/test_core.py` | Test hashing, candidates, sparse UDIMs, safe inventory membership and review revalidation using mocked `bpy`. |
| `tests/test_package.py` | Test synthetic release membership, reproducibility, hashes, byte preservation and failure cleanup. |
| `tests/test_receipt.py` | Test real receipt CLI output, validation, recovery and failure handling without Blender. |
| `texture_branch/core.py` | Require every candidate tile to belong to the safe inventory. |

**Files to delete:** none. Apply these complete files at their repo-relative
paths over the existing checkout. The maintenance ZIP contains only changed or
new text files, with no wrapper directory.

**Suggested PR title:** Fix texture path validation and add Blender-free Python checks

**Suggested GitHub description:** Safely branch Blender textures for selected assets, with shared-material isolation and verifiable recovery receipts.
