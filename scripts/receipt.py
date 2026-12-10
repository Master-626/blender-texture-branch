"""Verify a branch pair, or recover a byte-identical copy of the surviving original."""
import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key: " + key)
        result[key] = value
    return result


def _load_receipt(path):
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
    if not isinstance(data, dict):
        raise ValueError("Receipt must be a JSON object.")
    if type(data.get("schema")) is not int or data["schema"] != 1:
        raise ValueError("Unsupported receipt schema; expected schema 1.")
    return data


def main(args=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipt", type=Path)
    p.add_argument("--restore-as", type=Path,
                   help="New sibling .blend (source and its textures must still exist)")
    p.add_argument("--json", dest="json_output", action="store_true",
                   help="Print one JSON object on success; errors still go to stderr")
    a = p.parse_args(args)
    receipt = a.receipt.absolute()
    if receipt.is_symlink() or not receipt.is_file():
        raise ValueError("Receipt must be a regular file.")
    d = _load_receipt(receipt)
    base = receipt.parent.resolve()

    def sibling(key):
        n = d[key]
        if (not isinstance(n, str) or Path(n).name != n
                or any(c in n for c in "/\\:\0") or not n.lower().endswith(".blend")):
            raise ValueError("Unexpected receipt filename")
        f = base / n
        if f.is_symlink() or not f.is_file() or sha(f) != d[key + "_sha256"]:
            raise ValueError(f"{key} checksum mismatch or file missing")
        return f

    source = sibling("source")
    output = sibling("output")
    if output.with_suffix(".branch.json").name != receipt.name:
        raise ValueError("Receipt belongs beside the named branch")
    if a.restore_as:
        out = a.restore_as.absolute()
        if (out.parent.resolve() != base or out.suffix.lower() != ".blend"
                or out.exists() or out.is_symlink()):
            raise ValueError("Restore needs a NEW sibling .blend")
        with tempfile.NamedTemporaryFile(dir=base, prefix=".restore-", delete=False) as fp:
            stage = Path(fp.name)
        try:
            shutil.copyfile(source, stage)
            if sha(stage) != d["source_sha256"]:
                raise ValueError("Source changed during recovery")
            os.link(stage, out)
        finally:
            stage.unlink(missing_ok=True)
    if a.json_output:
        print(json.dumps({
            "schema": 1,
            "verified": True,
            "source": source.name,
            "source_sha256": d["source_sha256"],
            "output": output.name,
            "output_sha256": d["output_sha256"],
            "restored_as": a.restore_as.name if a.restore_as else None,
        }, sort_keys=True))
    else:
        print("Source and branch verified", d["source_sha256"], d["output_sha256"])
        if a.restore_as:
            print("Recovered original bytes to", a.restore_as.name)


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, TypeError, ValueError) as e:
        raise SystemExit(str(e))
