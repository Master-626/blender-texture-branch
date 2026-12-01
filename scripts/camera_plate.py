"""Render the current Atlas camera at matching settings without modifying the .blend."""
import argparse,sys
from pathlib import Path
import bpy
parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--out",required=True,type=Path)
args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
scene=bpy.context.scene
if not scene.camera or scene.camera.name!="Gallery Camera":
    raise ValueError("Only the original Atlas fixture or its reviewed branch is accepted.")
if args.out.exists():raise ValueError("Use a new PNG destination.")
args.out.parent.mkdir(parents=True,exist_ok=True)
scene.render.engine="CYCLES";scene.cycles.device="CPU";scene.cycles.samples=24;scene.cycles.use_denoising=True
scene.render.use_stamp_filename=False  # Do not publish a workstation path in PNG metadata.
scene.render.image_settings.file_format="PNG";scene.render.filepath=str(args.out.resolve())
bpy.ops.render.render(write_still=True)
print("ATLAS_CAMERA_RENDER",args.out.name,flush=True)
