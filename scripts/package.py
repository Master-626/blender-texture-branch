"""Build reproducible source, extension and sample ZIPs from the explicit release file list."""
import argparse, hashlib, tempfile, zipfile
from pathlib import Path, PurePosixPath
ROOT=Path(__file__).resolve().parents[1]
VER="0.1.0"
BIN={".png",".jpg",".mp4",".blend",".webm",".ico"}
TEXT={".toml",".md",".json",".txt",".css",".html",".py",".svg",".yml",".js",".sh"}
SPECIAL={"LICENSE",".gitignore",".gitattributes",".nojekyll"}
def data(name):
    p=ROOT/name
    b=p.read_bytes()
    if p.suffix in BIN:return b
    if p.suffix in TEXT or p.name in SPECIAL:return b.replace(b"\r\n",b"\n")
    raise ValueError("Unreviewed file type: "+name)
def zipit(path,entries):
    with zipfile.ZipFile(path,"x") as out:
        for name,b in sorted(entries):
            z=zipfile.ZipInfo(name,(2020,1,1,0,0,0));z.create_system=3;z.external_attr=0o100644<<16
            out.writestr(z,b)
    with zipfile.ZipFile(path) as f:
        assert f.testzip() is None
def build(dest):
    names=(ROOT/"release-files.txt").read_text(encoding="utf8").splitlines()
    if names!=sorted(set(names)):raise ValueError("File list must be unique and sorted")
    for n in names:
        p=ROOT/n
        if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(ROOT) or ".." in PurePosixPath(n).parts or ":" in n or "\\" in n or PurePosixPath(n).as_posix()!=n:raise ValueError(n)
    dest=Path(dest).absolute()
    if dest.exists() or dest.is_symlink():raise FileExistsError("Choose a new release directory")
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as td:
        stage=Path(td)/"release";stage.mkdir()
        zipit(stage/f"blender-texture-branch-{VER}-source.zip",[(f"blender-texture-branch-{VER}/"+n,data(n)) for n in names])
        zipit(stage/f"texture_branch-{VER}.zip",[(n.split("/",1)[1],data(n)) for n in names if n.startswith("texture_branch/")]+[("LICENSE",data("LICENSE"))])
        zipit(stage/f"atlas-fixture-{VER}.zip",[(n.removeprefix("examples/"),data(n)) for n in names if n.startswith("examples/")]+[(n,data(n)) for n in ("LICENSE","LICENSE-ASSETS.md","scripts/make_atlas.py")])
        sums="".join(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+p.name+"\n" for p in sorted(stage.iterdir()))
        (stage/"SHA256SUMS.txt").write_text(sums,encoding="ascii",newline="\n")
        stage.rename(dest)
    print(sums,end="")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True);build(p.parse_args().out)
