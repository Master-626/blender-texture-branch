"""Blender-native RNA controls. Review state is transient, never a scene edit."""
import textwrap
from pathlib import Path

import bpy
import bpy.utils.previews
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, IntProperty, PointerProperty, StringProperty
from bpy.types import Operator, Panel, PropertyGroup, UIList

from . import core

_state = {"plan":None, "session":None, "overrides":{}, "message":"", "handoff":None}
_previews = None


def _clear():
    _state.update(plan=None, session=None, overrides={}, message="", handoff=None)
    if _previews is not None:
        _previews.clear()


def _update(self, context):
    _clear()


@persistent
def _on_load(_):
    _clear()


class TB_ImageRow(PropertyGroup):
    status: StringProperty()
    targets: IntProperty()
    peers: IntProperty()


class TB_Settings(PropertyGroup):
    scope_type: EnumProperty(name="Scope", items=[("OBJECT","Object","One object"),("COLLECTION","Collection","All objects in the chosen collection")], update=_update)
    object_name: StringProperty(name="Object", update=_update)
    collection_name: StringProperty(name="Collection", update=_update)
    replacement_root: StringProperty(name="Replacement folder", subtype="DIR_PATH", options={"PATH_SUPPORTS_BLEND_RELATIVE"}, update=_update)
    output_name: StringProperty(name="Copy filename", description="A new .blend alongside the original", default="")
    show_paths: BoolProperty(name="Node paths", default=False)
    rows: CollectionProperty(type=TB_ImageRow)
    row_index: IntProperty(name="Reviewed image", default=0)


def _settings(context):
    return context.window_manager.texture_branch_settings


def _scope(context,s):
    name = s.object_name if s.scope_type=="OBJECT" else s.collection_name
    if not name:
        fallback=context.active_object if s.scope_type=="OBJECT" else context.collection
        name=fallback.name if fallback else ""
    return name


def _session(context,s):
    return (bpy.data.filepath,s.scope_type,_scope(context,s),bpy.path.abspath(s.replacement_root) if s.replacement_root else "")


def _store(context,p):
    s=_settings(context)
    selected=s.rows[s.row_index].name if 0<=s.row_index<len(s.rows) else None
    s.rows.clear()
    for i,im in enumerate(p["images"]):
        row=s.rows.add();row.name=im["image"];row.status=im["status"]
        row.targets=len(im.get("target_objects",[]));row.peers=len(im.get("other_objects",[]))
        if row.name == selected: s.row_index=i
    s.row_index=max(0,min(s.row_index,len(s.rows)-1))
    _state.update(plan=p,session=_session(context,s),message="",handoff=None)


def _scan(context):
    s=_settings(context); _,kind,name,root=_session(context,s)
    if not bpy.data.filepath: raise ValueError("Save the source .blend first.")
    if not name: raise ValueError("Choose an object or collection to review.")
    if not root or not Path(root).is_dir(): raise ValueError("Choose an existing replacement folder.")
    if _state["session"]!=_session(context,s):
        _state["overrides"]={}
    p=core.plan(kind,name,root,overrides=dict(_state["overrides"]))
    _store(context,p)
    return p


def _failure(op,exc):
    message=str(exc) or type(exc).__name__
    _state["message"]=message
    op.report({"WARNING"},message[:360])
    return {"CANCELLED"}


def _redraw(context):
    for win in context.window_manager.windows:
        for area in win.screen.areas:
            if area.type=="VIEW_3D": area.tag_redraw()


class TB_OT_use_active(Operator):
    bl_idname="texture_branch.use_active"; bl_label="Use active"; bl_description="Review the current active object or collection"
    def execute(self,context):
        s=_settings(context)
        if s.scope_type=="OBJECT" and context.active_object: s.object_name=context.active_object.name
        elif s.scope_type=="COLLECTION" and context.collection: s.collection_name=context.collection.name
        else: return _failure(self,ValueError("Nothing active in this view layer."))
        return {"FINISHED"}


class TB_OT_scan(Operator):
    bl_idname="texture_branch.scan";bl_label="Review textures";bl_description="Read source users and replacement candidates without changing the scene"
    def execute(self,context):
        try:
            p=_scan(context)
            self.report({"INFO"},f"Reviewed {len(p['images'])} image(s); {len(p['blockers'])} blocker(s)")
            _redraw(context);return {"FINISHED"}
        except Exception as exc:
            _state["plan"]=None
            return _failure(self,exc)


class TB_OT_choose(Operator):
    bl_idname="texture_branch.choose";bl_label="Choose";bl_description="Select this exact candidate and recalculate the review"
    image_name: StringProperty(); candidate: StringProperty()
    def execute(self,context):
        try:
            p=_state["plan"]
            if not p or _state["session"]!=_session(context,_settings(context)): raise ValueError("Review the current scope first.")
            row=next(r for r in p["images"] if r["image"]==self.image_name)
            if self.candidate not in row["candidates"]: raise ValueError("Candidate no longer belongs to this review.")
            _state["overrides"][self.image_name]=self.candidate
            _scan(context);_redraw(context);return {"FINISHED"}
        except Exception as exc:
            _state["plan"]=None
            return _failure(self,exc)


class TB_OT_reset_choice(Operator):
    bl_idname="texture_branch.reset_choice";bl_label="Clear choice";bl_description="Return to automatic unique-match review for this image"
    image_name:StringProperty()
    def execute(self,context):
        try:
            _state["overrides"].pop(self.image_name,None)
            _scan(context);_redraw(context);return {"FINISHED"}
        except Exception as exc:
            _state["plan"]=None
            return _failure(self,exc)


def _output(s):
    src=Path(bpy.data.filepath)
    name=s.output_name.strip() or (src.stem+".branch.blend")
    if Path(name).name!=name or "/" in name or "\\" in name or not name.lower().endswith(".blend"):
        raise ValueError("Enter only a sibling filename ending in .blend, not a directory.")
    dest=src.with_name(name)
    if dest==src: raise ValueError("The copy cannot replace the source scene.")
    return dest


class TB_OT_apply(Operator):
    bl_idname="texture_branch.apply";bl_label="Write branch copy";bl_description="Apply only the reviewed choices to a new sibling .blend and write its handoff JSON"
    def execute(self,context):
        s=_settings(context)
        try:
            p=_state["plan"]
            if not p or _state["session"]!=_session(context,s): raise ValueError("Scope changed. Review textures again.")
            if not p["ok"]: raise ValueError("Resolve the review blockers before writing a copy.")
            out=_output(s)
            # Re-scan immediately before applying to catch edits to source/users/candidates.
            check=core.plan(s.scope_type,_scope(context,s),bpy.path.abspath(s.replacement_root),overrides=dict(_state["overrides"]))
            if not check["ok"] or check["fingerprint"]!=p["fingerprint"]:
                _store(context,check)
                raise ValueError("Inputs changed. Inspect the refreshed review before applying.")
            manifest=core.apply(p,str(out))
            _state.update(handoff={"output":str(out),"sidecar":str(out.with_suffix(".branch.json")),"manifest":manifest},message="")
            self.report({"INFO"},"Wrote branch copy and handoff JSON")
            _redraw(context);return {"FINISHED"}
        except Exception as exc:
            return _failure(self,exc)


class TB_OT_folder(Operator):
    bl_idname="texture_branch.open_folder";bl_label="Open output folder"
    def execute(self,context):
        handoff=_state.get("handoff")
        if not handoff:return {"CANCELLED"}
        bpy.ops.wm.path_open(filepath=str(Path(handoff["output"]).parent))
        return {"FINISHED"}


class TB_UL_images(UIList):
    def draw_item(self,context,layout,data,item,icon,active_data,active_propname,index):
        row=layout.row(align=True)
        row.label(text=item.name,icon="IMAGE_DATA")
        row.label(text=_status_label(item.status),icon=_status_icon(item.status))


def _status_label(status):
    return str(status).replace("_"," ").title()


def _status_icon(status):
    if status=="READY": return "CHECKMARK"
    if status=="AMBIGUOUS": return "QUESTION"
    return "ERROR"


def _wrapped(box,text,width=44,icon=None):
    for i,line in enumerate(textwrap.wrap(str(text), max(18,width),break_long_words=True,break_on_hyphens=False) or [""]):
        box.label(text=line,icon=icon if i==0 and icon else "NONE")


def _short(path,root):
    try: return str(Path(path).relative_to(root))
    except ValueError: return str(path)


def _preview(path,tiles):
    if not path or _previews is None: return 0
    actual=bpy.path.abspath(str(path))
    if "<UDIM>" in actual:
        targets=[actual.replace("<UDIM>",str(tile)) for tile in (tiles or [1001])]
        actual=next((f for f in targets if Path(f).is_file()),targets[0])
    f=Path(actual)
    if not f.is_file():return 0
    key=str(f)+":"+str(f.stat().st_mtime_ns)
    try:
        if key not in _previews:
            # Backend can reject an unsupported preview format. Leave its path intact.
            _previews.load(key,str(f),"IMAGE")
        return _previews[key].icon_id
    except (ValueError,KeyError,RuntimeError,OSError):
        return 0


class TB_PT_workbench(Panel):
    bl_label="Texture Branch"; bl_idname="TB_PT_workbench";bl_space_type="VIEW_3D";bl_region_type="UI";bl_category="Texture Branch"

    def draw(self,context):
        layout=self.layout;s=_settings(context)
        width=max(22,min(65,int(context.region.width / (7.3*max(1,context.preferences.system.ui_scale)))-6))
        layout.label(text="Local texture handoff",icon="MATERIAL")
        line=layout.row(align=True);line.prop(s,"scope_type",expand=True)
        sel=layout.row(align=True)
        if s.scope_type=="OBJECT": sel.prop_search(s,"object_name",bpy.data,"objects",text="",icon="OBJECT_DATA")
        else: sel.prop_search(s,"collection_name",bpy.data,"collections",text="",icon="OUTLINER_COLLECTION")
        sel.operator("texture_branch.use_active",text="Active",icon="EYEDROPPER")
        if not (s.object_name if s.scope_type=="OBJECT" else s.collection_name): layout.label(text="Active: "+(_scope(context,s) or "none"))
        layout.prop(s,"replacement_root",text="Folder")
        layout.operator("texture_branch.scan",icon="VIEWZOOM")
        p=_state["plan"] if _state["session"]==_session(context,s) else None
        if _state["message"]:
            box=layout.box();box.alert=True;_wrapped(box,_state["message"],width,"ERROR")
        if not p:
            _wrapped(layout,"Choose a scope and replacement folder, then review before writing.",width)
            return
        layout.separator()
        if p["ok"]:layout.label(text="Ready to branch",icon="CHECKMARK")
        else:layout.label(text=f"Review blocked · {len(p['blockers'])} issue(s)",icon="ERROR")
        if p["images"]:
            layout.template_list("TB_UL_images","images",s,"rows",s,"row_index",rows=min(4,max(1,len(s.rows))))
            im=p["images"][min(max(0,s.row_index),len(p["images"])-1)]
            box=layout.box().column(align=True);box.label(text=im["image"],icon="IMAGE_DATA")
            users=im.get("target_objects",[]); peers=im.get("other_objects",[])
            _wrapped(box,"In scope: "+(", ".join(users) or "none"),width)
            _wrapped(box,"Other users: "+(", ".join(peers) or "none"),width)
            _wrapped(box,"Source: "+(_short(im["source_path"],Path(bpy.data.filepath).parent) if im.get("source_path") else "no file"),width)
            if im.get("tiles"): _wrapped(box,"Required tiles: "+", ".join(map(str,im["tiles"])),width)
            paths=im.get("paths",[])
            if paths:
                box.prop(s,"show_paths",text=f"Node paths ({len(paths)})",icon="TRIA_DOWN" if s.show_paths else "TRIA_RIGHT",emboss=False)
                if s.show_paths:
                    for path in paths: _wrapped(box,path,width)
            if im["candidates"]:
                layout.label(text="Replacement candidates",icon="FILE_IMAGE")
            for candidate in im["candidates"]:
                box=layout.box()
                cap=_short(candidate,_state["session"][-1])
                line=box.row(align=True);thumb=_preview(candidate,im.get("tiles"))
                if thumb:line.template_icon(icon_value=thumb,scale=2.4)
                col=line.column(align=True); parts=Path(cap).parts
                if len(parts)>1: _wrapped(col," / ".join(parts[:-1]),max(20,width-9))
                _wrapped(col,parts[-1] if parts else cap,max(20,width-9))
                if candidate==im.get("chosen"): col.label(text="Selected",icon="CHECKMARK")
                else:
                    op=col.operator("texture_branch.choose",text="Choose exact file")
                    op.image_name=im["image"];op.candidate=candidate
            if im["image"] in _state["overrides"]:
                op=layout.operator("texture_branch.reset_choice",text="Clear explicit choice",icon="LOOP_BACK");op.image_name=im["image"]
        if p["blockers"]:
            box=layout.box()
            for reason in p["blockers"][:6]:_wrapped(box,reason,width,"ERROR")
            if len(p["blockers"])>6:box.label(text=f"+ {len(p['blockers'])-6} additional blockers")
        layout.separator()
        layout.prop(s,"output_name",text="Copy")
        if not s.output_name: layout.label(text=Path(bpy.data.filepath).stem+".branch.blend",icon="FILE_BLEND")
        action=layout.row();action.enabled=bool(p["ok"]);action.operator("texture_branch.apply",icon="DUPLICATE")
        if _state["handoff"]:
            h=_state["handoff"];box=layout.box();box.label(text="Branch written",icon="CHECKMARK")
            _wrapped(box,Path(h["output"]).name+" + "+Path(h["sidecar"]).name,width)
            _wrapped(box,"Keep the source scene and original textures. The JSON records reverse mappings.",width)
            box.operator("texture_branch.open_folder",icon="FILE_FOLDER")


_CLASSES=(TB_ImageRow,TB_Settings,TB_OT_use_active,TB_OT_scan,TB_OT_choose,TB_OT_reset_choice,TB_OT_apply,TB_OT_folder,TB_UL_images,TB_PT_workbench)


def register():
    global _previews
    for c in _CLASSES:bpy.utils.register_class(c)
    bpy.types.WindowManager.texture_branch_settings=PointerProperty(type=TB_Settings)
    _previews=bpy.utils.previews.new()
    if _on_load not in bpy.app.handlers.load_post:bpy.app.handlers.load_post.append(_on_load)


def unregister():
    global _previews
    if _on_load in bpy.app.handlers.load_post:bpy.app.handlers.load_post.remove(_on_load)
    _clear()
    if _previews is not None:bpy.utils.previews.remove(_previews);_previews=None
    del bpy.types.WindowManager.texture_branch_settings
    for c in reversed(_CLASSES):bpy.utils.unregister_class(c)
