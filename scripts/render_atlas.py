"""Render the original and processed collection with the exact same Blender camera.

blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python scripts/render_atlas.py -- --out NEW_FOLDER
"""
import argparse
from pathlib import Path
import shutil
import sys
import tempfile

import bpy

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from texture_branch.core import apply,plan


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    out=p.parse_args(sys.argv[sys.argv.index("--")+1:]).out.resolve()
    if out.exists():raise ValueError("Use a new directory for the camera plate pair.")
    out.mkdir(parents=True)
    def render(file,name):
        bpy.ops.wm.open_mainfile(filepath=str(file),load_ui=False,use_scripts=False)
        s=bpy.context.scene
        s.render.use_stamp=False
        s.render.image_settings.file_format='JPEG';s.render.image_settings.quality=95
        s.render.filepath=str(out/name)
        bpy.ops.render.render(write_still=True)
    with tempfile.TemporaryDirectory(prefix="atlas-render-") as tmp:
        album=Path(tmp)/"atlas";shutil.copytree(ROOT/"examples/atlas",album)
        original=album/"source.blend"
        render(original,"atlas-before.jpg")
        bpy.ops.wm.open_mainfile(filepath=str(original),load_ui=False,use_scripts=False)
        processed=album/"processed.blend"
        apply(plan("COLLECTION","Expedition Assets",str(album/"replacement/ready")),processed)
        render(processed,"atlas-after.jpg")


if __name__=='__main__':main()
