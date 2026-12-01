"""Test the *distributed* extension, specimen and command-line interface in a fresh Blender profile."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import zipfile

VER="0.1.0"

def sha(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp,"sha256").hexdigest()


def extract(zip_path, dest):
    with zipfile.ZipFile(zip_path) as z:
        names=z.namelist()
        assert len(set(names))==len(names) and z.testzip() is None
        for n in names:
            p=PurePosixPath(n)
            if p.is_absolute() or ".." in p.parts or "\\" in n or ":" in n:
                raise ValueError("Unexpected archive entry")
        z.extractall(dest)


def check(blender, dist):
    ext=dist/f"texture_branch-{VER}.zip"
    sourcekit=dist/f"blender-texture-branch-{VER}-source.zip"
    fixturekit=dist/f"atlas-fixture-{VER}.zip"
    listed={n:d for d,n in (line.split() for line in (dist/"SHA256SUMS.txt").read_text().splitlines())}
    assert {p.name:sha(p) for p in (ext,sourcekit,fixturekit)}==listed
    with tempfile.TemporaryDirectory(prefix="texture-branch-qa-") as tmp:
        w=Path(tmp); profile=w/"blender-user"
        for child in ["config","extensions","scripts","datafiles"]:
            (profile/child).mkdir(parents=True)
        env={k:v for k,v in os.environ.items() if not k.startswith("BLENDER_USER_")}
        env.update(BLENDER_USER_RESOURCES=str(profile),BLENDER_USER_CONFIG=str(profile/"config"),
                   BLENDER_USER_EXTENSIONS=str(profile/"extensions"),BLENDER_USER_SCRIPTS=str(profile/"scripts"),
                   BLENDER_USER_DATAFILES=str(profile/"datafiles"),PYTHONNOUSERSITE="1")
        def run(step, argv, code=0):
            r=subprocess.run([str(a) for a in argv],cwd=w,env=env,stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding="utf-8",errors="replace",
                             timeout=180,check=False)
            if r.returncode!=code:
                raise AssertionError(f"{step}: expected exit {code}, got {r.returncode}\n{r.stdout[-4200:]}")
            print(f"PASS {step} (exit {r.returncode})",flush=True)
            return r.stdout
        extract(sourcekit,w/"source"); extract(fixturekit,w/"example")
        repo=w/"source"/f"blender-texture-branch-{VER}"
        atlas=w/"example"/"atlas"
        scene=atlas/"source.blend"
        original=sha(scene)
        common=[blender,"--background","--offline-mode","--disable-autoexec","--threads","1"]
        run("install extension offline into empty profile",[*common,"--command","extension","install-file","--repo","user_default","--enable",ext])
        # Load the *installed* extension (not the unpacked source). Its actual RNA
        # panel and operator must be registered in a fresh second Blender process.
        installed_test=w/"installed_test.py"
        installed_test.write_text("""
import importlib, json, os
from pathlib import Path
import bpy
pkg=importlib.import_module("bl_ext.user_default.texture_branch")
assert Path(pkg.__file__).resolve().is_relative_to(Path(os.environ["BLENDER_USER_EXTENSIONS"]).resolve())
assert "bl_ext.user_default.texture_branch" in bpy.context.preferences.addons
assert bpy.types.TB_PT_workbench.bl_region_type=="UI"
s=bpy.context.window_manager.texture_branch_settings
s.scope_type="COLLECTION";s.collection_name="Expedition Assets"
s.replacement_root=str(Path(bpy.data.filepath).parent/"replacement"/"ready")
assert bpy.ops.texture_branch.scan()=={"FINISHED"}
assert sorted((row.name,row.status) for row in s.rows)==[("Beacon Inlay","READY"),("Stoneware Surface","READY")]
print("INSTALLED_EXTENSION_RNA_OK")
""", encoding="utf-8")
        out=run("restart Blender, verify installed panel and invoke real review operator",
                [*common,scene,"--python-exit-code","29","--python",installed_test])
        assert "INSTALLED_EXTENSION_RNA_OK" in out
        def cli(step, *args, code=0):
            return run(step,[*common,"--factory-startup",scene,"--python-exit-code","29",
                            "--python",repo/"scripts"/"branch.py","--",*args],code)
        opts=("plan","--scope","COLLECTION","--name","Expedition Assets")
        bad,good=w/"blocked.json",w/"ready.json"
        output=atlas/"branch copy.blend"; receipt=output.with_suffix(".branch.json")
        cli("incomplete/ambiguous candidates produce blocked review",*opts,"--root",atlas/"replacement/review","--out",bad,code=29)
        b=json.loads(bad.read_text(encoding="utf-8"));assert not b["ok"]
        assert {r["status"] for r in b["images"]}=={"AMBIGUOUS","INCOMPLETE_UDIM"}
        cli("blocked plan cannot produce a partial handoff","apply","--plan",bad,"--out",output,code=29)
        assert not output.exists() and not receipt.exists()
        cli("rerun against complete candidates",*opts,"--root",atlas/"replacement/ready","--out",good)
        cli("publish verified branch pair","apply","--plan",good,"--out",output)
        assert sha(scene)==original
        old_output=sha(output)
        cli("refuse overwrite","apply","--plan",good,"--out",output,code=29)
        assert sha(output)==old_output and sha(scene)==original
        recovery=repo/"scripts"/"receipt.py"
        run("verify published scene bytes",[sys.executable,recovery,receipt])
        restored=atlas/"restored.blend"
        run("recover verified original into fresh sibling",[sys.executable,recovery,receipt,"--restore-as",restored])
        assert sha(restored)==original
        run("refuse existing restoration destination",[sys.executable,recovery,receipt,"--restore-as",restored],code=1)
        with output.open("ab") as fp: fp.write(b"tamper-test")
        reserved=atlas/"must-not-exist.blend"
        run("tampered branch blocks restoration",[sys.executable,recovery,receipt,"--restore-as",reserved],code=1)
        assert not reserved.exists() and sha(scene)==original
    print("RELEASE ACCEPTED — 3 real kits; isolated installation, registered panel, CLI branch, refusal and recovery.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--blender",required=True,type=Path,help="Official Blender 4.5.16 executable")
    p.add_argument("--dist",required=True,type=Path,help="Directory of release ZIPs and SHA256SUMS.txt")
    a=p.parse_args()
    check(a.blender.resolve(strict=True), a.dist.resolve(strict=True))
