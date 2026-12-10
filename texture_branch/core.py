"""Blender-local texture branching, v1. All planning is read-only.

A fresh Blender process performs the mutations. The interactive session is
never repointed or saved. A branch is complete only when BOTH its scene and
JSON receipt exist. Use only on trusted, locally owned inputs.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import uuid

import bpy


def _sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _canon(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf8")


def _abs(value):
    return Path(bpy.path.abspath(str(value))).expanduser().resolve()


def _label(path, base):
    try:
        return os.path.relpath(path, base).replace(os.sep, "/")
    except ValueError:  # Different Windows drive; no relative spelling exists.
        return str(path)


def _tiles(path, required):
    return [Path(str(path).replace("<UDIM>", str(i))) for i in required] if required else [Path(path)]


def _scope(kind, name):
    if kind == "OBJECT":
        ob = bpy.data.objects.get(name)
        if ob is None:
            raise ValueError("Unknown object: " + name)
        return [ob]
    if kind == "COLLECTION":
        col = bpy.data.collections.get(name)
        if col is None:
            raise ValueError("Unknown collection: " + name)
        return sorted(col.all_objects, key=lambda x: x.name)
    raise ValueError("Scope type must be OBJECT or COLLECTION.")


def _walk(tree, prefix=(), ancestors=()):
    if tree is None:
        return
    if tree in ancestors or len(ancestors) >= 48:
        raise ValueError("Recursive or excessively deep shader group at " + " / ".join(prefix))
    for node in sorted(tree.nodes, key=lambda n: n.name):
        path = prefix + (node.name,)
        if node.type in {"TEX_IMAGE", "TEX_ENVIRONMENT"}:
            yield path, node.image, ancestors + (tree,)
        child = getattr(node, "node_tree", None)
        if child is not None:
            yield from _walk(child, path, ancestors + (tree,))


def _local(id_):
    return id_ is None or (not getattr(id_, "library", None) and not getattr(id_, "override_library", None))


def _inventory(root):
    # Recursive, case-insensitive basename lookup. Never follow directory links
    # or admit a symlink/junction whose real target escapes the selected root.
    result = {}
    def is_link(path):
        attrs = getattr(path.lstat(), "st_file_attributes", 0)
        return path.is_symlink() or bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))
    def walk_error(error):
        raise ValueError("Cannot inspect all of the candidate directory: " + str(error))
    for parent, dirs, files in os.walk(root, followlinks=False, onerror=walk_error):
        dirs[:] = sorted(d for d in dirs if not is_link(Path(parent) / d)
                         and (Path(parent) / d).resolve().is_relative_to(root))
        for name in sorted(files):
            p = Path(parent) / name
            if is_link(p) or not p.is_file() or not p.resolve().is_relative_to(root):
                continue
            result.setdefault(name.casefold(), []).append(p)
    return result


def _candidate_details(path, required, candidate_files):
    fs = _tiles(path, required)
    # Every required tile must have passed the inventory's link/root checks.
    # is_file() alone would follow a sibling symlink omitted by the inventory.
    present = [p in candidate_files and p.is_file() for p in fs]
    missing = [i for i, exists in zip(required, present) if not exists]
    return {"path": str(path), "missing_tiles": missing,
            "complete": all(present)}


def plan(scope_type, scope_name, replacement_root, overrides=None):
    """Inspect a saved scene and a candidate tree. Return a JSON-serializable review.

    overrides is {Blender image name: one of the exact candidate paths}. An
    override never bypasses the directory, file format, or tile-completeness checks.
    """
    if not bpy.data.filepath:
        raise ValueError("Save the original .blend before planning.")
    source = Path(bpy.data.filepath).resolve()
    if not source.is_file():
        raise ValueError("Original .blend is missing.")
    if not str(replacement_root).strip():
        raise ValueError("Choose the replacement texture directory.")
    root = _abs(replacement_root)
    if not root.is_dir():
        raise ValueError("Replacement texture directory does not exist.")
    kind, name = str(scope_type).upper(), str(scope_name)
    targets = _scope(kind, name)
    target_set = set(targets)
    overrides = {} if overrides is None else overrides
    if not isinstance(overrides, dict) or not all(isinstance(k, str) and isinstance(v, str) for k,v in overrides.items()):
        raise ValueError("Overrides must map image names to selected candidate paths.")
    blockers = []
    # Blender 4.5 reports is_dirty even immediately after a background file load.
    # The disposable worker re-plans from the saved file before any edit.
    if not bpy.app.background and bpy.data.is_dirty:
        blockers.append("Scene has unsaved edits. Save or reopen the intended original, then preview again.")
    if not targets:
        blockers.append("The scope is empty.")
    # An object ID cannot be changed in one link/instance of a collection only.
    if kind == "COLLECTION":
        selected_col = bpy.data.collections[name]
        descendants = {selected_col, *selected_col.children_recursive}
        for ob in targets:
            outside = sorted(c.name for c in ob.users_collection if c not in descendants)
            if outside:
                blockers.append("Object also directly linked outside the chosen collection: "
                                + ob.name + " (" + ", ".join(outside) + "). Isolate the object first.")
    for instance in bpy.data.objects:
        if instance.instance_type == "COLLECTION" and instance.instance_collection:
            visible = target_set.intersection(instance.instance_collection.all_objects)
            if visible or instance in target_set:
                blockers.append("Collection instancing is not an isolated material-slot scope: "
                                + instance.name + ". Make instances real or choose another scope.")
    for ob in targets:
        if any(mod.type == "NODES" for mod in ob.modifiers) or len(ob.particle_systems):
            blockers.append("Procedural/particle materials or instances cannot be traced safely: " + ob.name)
    # One graph walk per distinct material, all objects across all scenes. Scan
    # assigned slots even when nodes are muted/disconnected: a conservative impact set.
    material_graphs = {}
    all_objects = {}
    target_info = {}
    for ob in sorted(bpy.data.objects, key=lambda o:o.name):
        for slot_no, slot in enumerate(ob.material_slots):
            mat = slot.material
            if not mat or not mat.use_nodes or not mat.node_tree:
                continue
            if mat not in material_graphs:
                material_graphs[mat] = list(_walk(mat.node_tree))
            for node_path, im, trees in material_graphs[mat]:
                if im is not None:
                    all_objects.setdefault(im, set()).add(ob.name)
                if ob not in target_set:
                    continue
                location = " / ".join([ob.name, str(slot_no), mat.name, *node_path])
                if im is None:
                    blockers.append("Unassigned image texture node: " + location)
                    continue
                info = target_info.setdefault(im, {"objects": set(), "paths": set()})
                info["objects"].add(ob.name)
                info["paths"].add(location)
                if ob.type != "MESH":
                    blockers.append("Only local mesh material slots can be branched: " + ob.name)
                if not all(_local(x) for x in (ob, ob.data, mat, *trees, im)):
                    blockers.append("Linked/library override not supported at: " + location)
                if any(getattr(x, "animation_data", None) for x in (mat, *trees, im)):
                    blockers.append("Animated shader/image dependencies need manual review at: " + location)
    entries = _inventory(root) if target_info else {}
    candidate_files = {path for paths in entries.values() for path in paths}
    users = bpy.data.user_map(subset=set(target_info)) if target_info else {}
    rows = []
    for im, info in sorted(target_info.items(), key=lambda x:x[0].name):
        orig = Path(bpy.path.abspath(im.filepath, library=im.library)).resolve()
        required = sorted(t.number for t in im.tiles) if im.source == "TILED" else []
        row = {"image":im.name, "source_path":str(orig), "kind":im.source,
               "status":"MISSING", "candidates":[], "candidate_details":[], "chosen":None,
               "tiles":required, "target_objects":sorted(info["objects"]),
               "other_objects":sorted(all_objects[im] - info["objects"]), "paths":sorted(info["paths"]),
               "direct_datablock_users":sorted(f"{id_.bl_rna.identifier}: {id_.name}" for id_ in users.get(im, ())),
               "source_hashes":{}, "replacement_hashes":{}, "reason":""}
        invalid = None
        if im.source not in {"TILED","FILE"} or im.packed_file or len(im.packed_files):
            invalid = ("UNSUPPORTED", "Use local, unpacked FILE/TILED images; packed, generated, movie and sequence inputs are not relinked.")
        elif not im.filepath or (required and orig.name.count("<UDIM>") != 1):
            invalid = ("UNSUPPORTED", "A tiled image needs an explicit <UDIM> filename and declared tiles.")
        elif im.source == "TILED" and not required:
            invalid = ("UNSUPPORTED", "Tiled image has no declared tiles.")
        elif im.is_dirty:
            invalid = ("UNSUPPORTED", "Save painted/dirty image data and re-preview.")
        if invalid is None:
            origin_files = _tiles(orig, required)
            if any(not x.is_file() for x in origin_files):
                invalid = ("SOURCE_MISSING", "Original image/tile missing: " + ", ".join(x.name for x in origin_files if not x.is_file()))
            else:
                row["source_hashes"] = {x.name:_sha(x) for x in origin_files}
        if invalid is not None:
            row["status"], row["reason"] = invalid
        else:
            if required:
                # Collect each distinct candidate template. Missing tiles stay
                # visible as incomplete candidates, not silently discarded.
                first, last = orig.name.split("<UDIM>")
                rx = re.compile("^" + re.escape(first) + r"([1-9][0-9]{3})" + re.escape(last) + "$", re.I)
                paths = set()
                for group in entries.values():
                    for path in group:
                        match = rx.fullmatch(path.name)
                        if match:
                            # Keep actual casing from disk; preserve distinct basenames on POSIX.
                            f, l = match.span(1)
                            paths.add(path.with_name(path.name[:f] + "<UDIM>" + path.name[l:]))
                candidates = sorted(paths, key=str)
            else:
                candidates = sorted(entries.get(orig.name.casefold(), []), key=str)
            details = [_candidate_details(x, required, candidate_files) for x in candidates]
            row["candidates"] = [str(p) for p in candidates]
            row["candidate_details"] = details
            selected = None
            if im.name in overrides:
                picked = _abs(overrides[im.name])
                if picked in candidates:
                    selected = candidates.index(picked)
                else:
                    row.update(status="INVALID_OVERRIDE", reason="Explicit choice is not in the reviewed candidate set.")
            elif len(candidates) == 1:
                selected = 0
            elif len(candidates) > 1:
                row.update(status="AMBIGUOUS", reason="Multiple same-name candidates. Choose one explicitly.")
            else:
                row.update(status="MISSING", reason="No matching replacement filename in the selected directory.")
            if selected is not None:
                choice, detail = candidates[selected], details[selected]
                row["chosen"] = str(choice)
                if not detail["complete"]:
                    row.update(status="INCOMPLETE_UDIM", reason="Missing required tile IDs: " + ", ".join(map(str,detail["missing_tiles"])))
                elif orig == choice:
                    row.update(status="UNCHANGED",reason="Already points at this template; no copy needed.")
                else:
                    row.update(status="READY", reason="Matched exact filename and complete tile set.")
                if detail["complete"]:
                    row["replacement_hashes"] = {p.name:_sha(p) for p in _tiles(choice,required)}
        if row["status"] not in {"READY", "UNCHANGED"}:
            blockers.append(f"{im.name}: {row['status']} — {row['reason']}")
        rows.append(row)
    unknown = sorted(set(overrides) - {r["image"] for r in rows})
    if unknown:
        blockers.append("Overrides refer to out-of-scope images: " + ", ".join(unknown))
    if not rows:
        blockers.append("No shader Image Texture/Environment Texture nodes assigned in this scope.")
    elif all(row["status"] == "UNCHANGED" for row in rows):
        blockers.append("All images already use these replacements. Nothing to branch.")
    result = {"schema":1,"source":str(source),"source_sha256":_sha(source),
              "replacement_root":str(root),"overrides":dict(sorted(overrides.items())),
              "scope":{"type":kind,"name":name,"objects":sorted(o.name for o in targets)},
              "blockers":sorted(set(blockers)), "images":rows, "ok":not blockers}
    result["fingerprint"] = hashlib.sha256(_canon(result)).hexdigest()
    return result


def _fresh(previous):
    if not isinstance(previous,dict) or previous.get("schema") != 1:
        raise ValueError("Invalid review. Run Preview first.")
    scope=previous["scope"]
    actual=plan(scope["type"], scope["name"], previous["replacement_root"], previous["overrides"])
    if not actual["ok"]:
        raise ValueError("Review blocked: " + "; ".join(actual["blockers"]))
    if _canon(actual) != _canon(previous):
        raise ValueError("Stale review: scope, source bytes or replacements changed. Preview again.")
    return actual


def _stage(review, output, staged):
    """Run only in the disposable Blender worker. Clone the changed dependency
    closure (one copy per unique original), never globally remap or edit originals.
    """
    fresh = _fresh(review)
    base = Path(fresh["source"]).parent
    chosen = {bpy.data.images[r["image"]]:r for r in fresh["images"] if r["status"]=="READY"}
    # Fail closed on unreadable replacement files, including every declared tile.
    for row in chosen.values():
        for file in _tiles(row["chosen"], row["tiles"]):
            probe = bpy.data.images.load(str(file), check_existing=False)
            try:
                if min(probe.size) <= 0:
                    raise ValueError("Cannot decode replacement image: " + file.name)
            finally:
                bpy.data.images.remove(probe)
    copied_images, copied_groups, copied_materials = {}, {}, {}
    reverse = {"images":[], "groups":[], "materials":[], "slots":[]}
    def branch_image(im):
        if im in copied_images:
            return copied_images[im]
        row = chosen[im]
        c = im.copy()
        c.name = im.name + " [branch]"
        # Worker source and final output have the same parent. Keep normal
        # Blender-relative paths whenever the disk layout permits it.
        c.filepath = bpy.path.relpath(row["chosen"], start=str(base))
        c.reload()
        if min(c.size) <= 0:
            raise ValueError("Branched image failed to load: " + c.name)
        if c.source=="TILED" and sorted(t.number for t in c.tiles) != row["tiles"]:
            raise ValueError("Tile IDs changed while loading " + c.name)
        copied_images[im]=c
        reverse["images"].append({"original":im.name,"copy":c.name,
                                  "old_path":_label(row["source_path"],base),
                                  "new_path":_label(row["chosen"],base),
                                  "tiles":row["tiles"],"old_sha256":row["source_hashes"],
                                  "new_sha256":row["replacement_hashes"]})
        return c
    needs={}
    def changes(tree):
        if tree not in needs:
            needs[tree]=any(im in chosen for _,im,_ in _walk(tree))
        return needs[tree]
    def rewrite(tree):
        for node in tree.nodes:
            if node.type in {"TEX_IMAGE","TEX_ENVIRONMENT"} and node.image in chosen:
                node.image = branch_image(node.image)
            group = getattr(node,"node_tree",None)
            if group is not None and changes(group):
                if not _local(group):
                    raise ValueError("Linked intermediate shader group cannot be branched: " + group.name)
                if group not in copied_groups:
                    clone = group.copy()
                    clone.name=group.name + " [branch]"
                    copied_groups[group]=clone
                    reverse["groups"].append({"original":group.name,"copy":clone.name})
                    rewrite(clone)
                node.node_tree=copied_groups[group]
    for ob_name in fresh["scope"]["objects"]:
        ob=bpy.data.objects[ob_name]
        for i,slot in enumerate(ob.material_slots):
            mat=slot.material
            if mat is None or not mat.use_nodes or not mat.node_tree or not changes(mat.node_tree):
                continue
            if mat not in copied_materials:
                clone=mat.copy()
                clone.name=mat.name + " [branch]"
                copied_materials[mat]=clone
                reverse["materials"].append({"original":mat.name,"copy":clone.name})
                rewrite(clone.node_tree)
            oldlink=slot.link
            slot.link="OBJECT"  # Do not mutate material slots on shared mesh data.
            slot.material=copied_materials[mat]
            reverse["slots"].append({"object":ob.name,"slot":i,"original_link":oldlink,
                                     "original_material":mat.name,"new_link":"OBJECT",
                                     "new_material":copied_materials[mat].name})
    bpy.context.preferences.filepaths.save_version = 0
    if 'FINISHED' not in bpy.ops.wm.save_as_mainfile(filepath=str(staged),copy=True, relative_remap=True):
        raise RuntimeError("Blender did not finish saving the staged branch.")
    # Check file inputs again before the caller atomically publishes anything.
    if _sha(Path(fresh["source"])) != fresh["source_sha256"]:
        raise ValueError("Original .blend changed during application; output discarded.")
    for row in fresh["images"]:
        for key, hashkey in (("chosen","replacement_hashes"),("source_path","source_hashes")):
            if any(_sha(f) != row[hashkey][f.name] for f in _tiles(row[key],row["tiles"])):
                raise ValueError("Image bytes changed while branching: " + row["image"])
    return {"schema":1,"tool":"Blender Texture Branch","blender":bpy.app.version_string,
            "source":Path(fresh["source"]).name,"source_sha256":fresh["source_sha256"],
            "output":output.name,"output_sha256":_sha(staged),"scope":fresh["scope"],
            "review_fingerprint":fresh["fingerprint"],"reverse":reverse,
            "policy":"Copy the changed shader dependency closure. Object-linked slots isolate shared mesh data. Original source file is the recovery authority.",
            "impact":[{"image":r["image"],"target_objects":r["target_objects"],"other_objects":r["other_objects"],
                       "datablock_users":r["direct_datablock_users"],"paths":r["paths"],"status":r["status"]} for r in fresh["images"]]}


def apply(plan_dict, output_path):
    """Apply the exact review in an isolated Blender and return its reverse receipt.

    Output must be a new sibling of the original. Existing outputs and residues
    from interrupted commits are never overwritten. No edits to the live session.
    """
    fresh=_fresh(plan_dict)
    source=Path(fresh["source"])
    raw=Path(bpy.path.abspath(str(output_path))).expanduser().absolute()
    if raw.is_symlink() or raw.exists():
        raise FileExistsError("Refusing to overwrite an existing output: " + raw.name)
    output=raw.resolve()
    if output == source or output.parent != source.parent or output.suffix.lower() != ".blend":
        raise ValueError("Choose a new sibling .blend next to the original (never overwrite the source).")
    sidecar=output.with_suffix(".branch.json")
    if sidecar.exists() or sidecar.is_symlink():
        raise FileExistsError("Reverse receipt already exists: " + sidecar.name)
    marker=uuid.uuid4().hex
    # A sibling file, not a subdirectory: Blender's // paths must resolve in
    # exactly the same directory before and after publishing the staged scene.
    staged=source.parent/(".texture-branch-"+marker+".blend")
    staged_json=source.parent/(".texture-branch-"+marker+".json")
    receipt_published=False
    try:
        with tempfile.TemporaryDirectory(prefix="texture-branch-worker-") as tmp:
            cfg=Path(tmp)/"review.json"
            cfg.write_bytes(_canon(fresh))
            argv=[bpy.app.binary_path,"--background","--factory-startup","--disable-autoexec","--threads","1",
                  str(source),"--python-exit-code","29","--python",str(Path(__file__).resolve()),
                  "--","--branch-worker",str(cfg),str(output),str(staged),str(staged_json)]
            done=subprocess.run(argv,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding="utf8",errors="replace",check=False)
            if done.returncode or not staged_json.is_file() or not staged.is_file():
                raise RuntimeError("Blender branch worker failed; original untouched. " + done.stdout[-2200:])
        data=json.loads(staged_json.read_text(encoding="utf8"))
        if data["output_sha256"] != _sha(staged) or data["source_sha256"] != _sha(source):
            raise ValueError("Staging checksum mismatch; nothing published.")
        # Hard-link creation gives atomic no-clobber on NTFS/APFS/ext4. Do not
        # fall back to rename-with-overwrite on systems lacking this facility.
        os.link(staged_json,sidecar)
        receipt_published=True
        os.link(staged,output)
        return data
    except BaseException:
        if (receipt_published and sidecar.exists() and staged_json.exists() and os.path.samefile(sidecar,staged_json)
                and not (output.exists() and staged.exists() and os.path.samefile(output,staged))):
            sidecar.unlink()
        raise
    finally:
        staged.unlink(missing_ok=True)
        staged_json.unlink(missing_ok=True)


def _worker_main():
    tail=sys.argv[sys.argv.index("--")+1:]
    if len(tail)!=5 or tail[0]!="--branch-worker" or not bpy.app.background:
        raise ValueError("Internal staged worker only. Use the add-on or CLI entry point.")
    cfg,out,stage,report=map(Path,tail[1:])
    result=_stage(json.loads(cfg.read_text(encoding="utf8")),out,stage)
    report.write_bytes(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2).encode("utf8")+b"\n")


if __name__=="__main__":
    _worker_main()
