"""Record the native sidebar in a visible Blender window (Atlas fixture copy only).
Pass after --: --frames EMPTY_DIR --media OUTPUT_DIR. This saves only Blender
framebuffers, not a desktop or other windows. See docs/native-review.md.
"""
import argparse,csv,json,sys,time,traceback
from pathlib import Path
import bpy
from mathutils import Vector

repo=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(repo))
import texture_branch
from texture_branch import panel
ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--frames",type=Path,required=True);ap.add_argument("--media",type=Path,required=True)
arg=ap.parse_args(sys.argv[sys.argv.index("--")+1:])
frames=arg.frames.resolve();media=arg.media.resolve()
frames.mkdir(parents=True,exist_ok=True);media.mkdir(parents=True,exist_ok=True)
if any(frames.iterdir()): raise ValueError("Use an empty frames directory.")
src=Path(bpy.data.filepath).resolve()
if src.name!="source.blend" or src.is_relative_to(repo) or "Atlas Vessel" not in bpy.data.objects:
    raise ValueError("Copy the complete examples/atlas directory OUTSIDE the repository and launch that source.blend.")
out=src.with_name("Vessel.clay.blend")
if out.exists() or out.with_suffix(".branch.json").exists():raise ValueError("Capture needs a fresh fixture copy.")
texture_branch.register()
bpy.context.preferences.view.show_splash=False
bpy.context.preferences.view.ui_scale=.78
s=bpy.context.window_manager.texture_branch_settings
s.object_name="Atlas Vessel";s.replacement_root="//replacement/review";s.output_name=out.name
def viewport():
    w=bpy.context.window_manager.windows[0];a=next(a for a in w.screen.areas if a.type=="VIEW_3D")
    return w,a
def snap(path):
    w,a=viewport()
    with bpy.context.temp_override(window=w,area=a):
        bpy.ops.screen.screenshot(filepath=str(path))
def setup():
    w,a=viewport()
    with bpy.context.temp_override(window=w,area=a):
        bpy.ops.screen.screen_full_area(use_hide_panels=False)
    _,a=viewport();sp=a.spaces.active
    sp.show_region_ui=True;sp.show_region_toolbar=False
    sp.region_3d.view_distance=7.0;sp.region_3d.view_location=(1.2,.4,1.16)
    sp.overlay.show_cursor=False;sp.overlay.show_extras=False;sp.show_gizmo=False
    sp.shading.type="MATERIAL"
    bpy.app.timers.register(category,first_interval=1)
def category():
    w,a=viewport();r=next(r for r in a.regions if r.type=="UI");r.active_panel_category="Texture Branch";a.tag_redraw()
    # Material Preview must finish compilation before capturing the review.
    bpy.app.timers.register(start,first_interval=38)
trace=[]; events=[]; tick0=None; states=set()
def start():
    global tick0
    tick0=time.monotonic();bpy.app.timers.register(tick,first_interval=.15)
def tick():
    try:return record()
    except Exception:
        (frames/"error.txt").write_text(traceback.format_exc(),encoding="utf-8")
        bpy.ops.wm.quit_blender()
def record():
    w,a=viewport();r=next(r for r in a.regions if r.type=="UI");t=time.monotonic()-tick0
    def once(mark,deadline,fn):
        if t>=deadline and mark not in states:
            fn();states.add(mark);events.append({"time":round(time.monotonic()-tick0,3),"action":mark})
    with bpy.context.temp_override(window=w,area=a,region=r):
        def scan():
            assert bpy.ops.texture_branch.scan()=={"FINISHED"}
            assert not panel._state["plan"]["ok"] and panel._state["plan"]["images"][0]["status"]=="AMBIGUOUS"
        once("review ambiguity",2.,scan)
        once("capture review",5.,lambda:snap(media/"review.png"))
        def choose():
            row=panel._state["plan"]["images"][0]
            chosen=next(c for c in row["candidates"] if "supplier-a" in c)
            assert bpy.ops.texture_branch.choose(image_name=row["image"],candidate=chosen)=={"FINISHED"}
            assert panel._state["plan"]["ok"]
        once("approve supplier-a",8.,choose)
        once("capture approval",10.,lambda:snap(media/"approved.png"))
        def apply():
            assert bpy.ops.texture_branch.apply()=={"FINISHED"},panel._state["message"]
            assert out.is_file() and out.with_suffix(".branch.json").is_file()
            assert bpy.data.filepath==str(src) and not bpy.data.is_dirty
        once("write isolated copy",12.,apply)
        def scroll():
            for i in range(6): bpy.ops.view2d.scroll_down()
        once("inspect handoff",14.,scroll)
        once("capture handoff",17.,lambda:snap(media/"handoff.png"))
    # Each recorded frame is taken from the live Blender framebuffer.
    filename=f"frame-{len(trace):04d}.png"
    snap(frames/filename)
    trace.append((filename,round(time.monotonic()-tick0,4)))
    if t>20:
        with (frames/"timing.csv").open("w",newline="",encoding="utf-8") as f:
            wr=csv.writer(f);wr.writerow(["file","seconds"]);wr.writerows(trace)
        (frames/"events.json").write_text(json.dumps(events,indent=2),encoding="utf-8")
        print("NATIVE_CAPTURE_PASS",len(trace),"frames",round(trace[-1][1],2),"seconds",flush=True)
        bpy.ops.wm.quit_blender();return None
    return .10
bpy.app.timers.register(setup,first_interval=.7)
