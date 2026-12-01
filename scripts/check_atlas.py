"""Test the distributed Atlas scene, two real Blender branches and failure recovery.

Run with --factory-startup --disable-autoexec --python-exit-code 1.
Only use the project-authored Atlas fixture. Never opens a user-supplied project.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from texture_branch.core import plan, apply


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {"FINISHED"}


def graph(obj):
    """Independent traversal of the actual reopened material slots, not plan data."""
    mat=obj.material_slots[0].material
    roots=[n.node_tree for n in mat.node_tree.nodes if n.type=='GROUP']
    assert len(roots)==1
    inners=[n.node_tree for n in roots[0].nodes if n.type=='GROUP']
    assert len(inners)==1
    paint=[n.image for n in inners[0].nodes if n.type=='TEX_IMAGE']
    assert len(paint)==1
    tiled=[n.image for n in mat.node_tree.nodes if n.type=='TEX_IMAGE']
    return mat,roots[0],inners[0],paint[0],tiled


def relative(image):
    assert image.filepath.startswith('//')
    return image.filepath[2:].replace('\\','/')


def fixture_check():
    vessel,beacon,twin=[bpy.data.objects[n] for n in ["Atlas Vessel","Atlas Beacon","Museum Twin"]]
    v,b,t=map(graph,(vessel,beacon,twin))
    assert vessel.data==twin.data and vessel.data!=beacon.data
    assert v==t and v[0]!=b[0] and v[1:4]==b[1:4]
    assert set(o.name for o in bpy.data.collections['Expedition Assets'].all_objects)=={'Atlas Vessel','Atlas Beacon'}
    assert relative(v[3])=='source/BaseColor.png'
    assert relative(b[4][0])=='source/Inlay.<UDIM>.png'
    assert sorted(x.number for x in b[4][0].tiles)==[1001,1002]
    assert tuple(v[3].size)==tuple(b[4][0].size)==(256,256)


def expect_refusal(fn, message=""):
    try: fn()
    except (ValueError,OSError,RuntimeError) as e:
        assert message.lower() in str(e).lower(),str(e)
    else: raise AssertionError("Expected a refused operation")


def execute():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--report',type=Path,help="Write a JSON receipt at a new path")
    args=ap.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    if args.report and args.report.exists():raise ValueError("Report output already exists.")
    verified=[]
    with tempfile.TemporaryDirectory(prefix="atlas-e2e-") as scratch:
        root=Path(scratch)/"atlas";shutil.copytree(ROOT/'examples/atlas',root)
        source=root/'source.blend';ready=root/'replacement/ready';review=root/'replacement/review';missing=root/'replacement/missing'
        durable={"source.blend":sha(source),**{p.relative_to(root).as_posix():sha(p) for p in root.rglob('*.png')}}
        def unchanged():
            assert all(sha(root/p)==digest for p,digest in durable.items())
        def rows(review):
            return {r['image']:r for r in review['images']}
        def scope(which='OBJECT', folder=ready, choices=None):
            name="Atlas Vessel" if which=='OBJECT' else "Expedition Assets"
            return plan(which,name,str(folder),choices)
        def no_commit(p):
            assert not p.exists() and not p.with_suffix('.branch.json').exists()
            assert not list(root.glob('.texture-branch-*'))
        load(source);fixture_check()
        assert not bpy.data.texts and not any(i.packed_file for i in bpy.data.images)
        verified.append("factory-clean portable fixture with nested groups, shared mesh and tiled UV material")
        ambiguous=scope(folder=review)
        coloring=rows(ambiguous)['Stoneware Surface']
        assert not ambiguous['ok'] and coloring['status']=='AMBIGUOUS'
        assert sorted(Path(p).parent.name for p in coloring['candidates'])==['supplier-a','supplier-b']
        assert coloring['other_objects']==['Atlas Beacon','Museum Twin'] and coloring['target_objects']==['Atlas Vessel']
        assert coloring['direct_datablock_users'] and coloring['paths']
        target=root/'object branch.blend'
        expect_refusal(lambda:apply(ambiguous,target));no_commit(target)
        assert rows(scope(folder=missing))['Stoneware Surface']['status']=='MISSING'
        assert rows(scope(folder=review,choices={'Stoneware Surface':str(ready/'BaseColor.png')}))['Stoneware Surface']['status']=='INVALID_OVERRIDE'
        verified.append("ambiguous candidates, excluded outsider choice and missing replacement are blocked")
        tiled=scope('COLLECTION',review)
        assert not tiled['ok']
        r=rows(tiled)['Beacon Inlay']
        assert r['status']=='INCOMPLETE_UDIM' and r['candidate_details'][0]['missing_tiles']==[1002]
        expect_refusal(lambda:apply(tiled,target));no_commit(target)
        verified.append("incomplete 1001/1002 UDIM refused without output")
        for leaf,im in [('BaseColor.png','Stoneware Surface'),('Inlay.1002.png','Beacon Inlay')]:
            tex=root/'source'/leaf
            backup=tex.with_suffix('.offline')
            tex.rename(backup)
            try:
                absent=scope('COLLECTION')
                assert not absent['ok'] and rows(absent)[im]['status']=='SOURCE_MISSING'
                expect_refusal(lambda:apply(absent,target));no_commit(target)
            finally:backup.rename(tex)
        verified.append("missing original still image or UDIM tile refused; restored sources are readable")
        override={'Stoneware Surface':str(review/'supplier-b/BaseColor.png')}
        approved=scope(folder=review,choices=override)
        assert approved['ok']
        # A replacement change between preview and apply requires a fresh review.
        f=Path(override['Stoneware Surface']);good=f.read_bytes()
        try:
            f.write_bytes(good+b'stale')
            expect_refusal(lambda:apply(approved,target),'stale');no_commit(target)
            f.write_bytes(b'not an image')
            broken=scope(folder=review,choices=override)
            expect_refusal(lambda:apply(broken,target));no_commit(target)
        finally:f.write_bytes(good)
        verified.append("stale bytes rejected; undecodable image fails inside worker without half-written output")
        # Refuse overwrites and unsupported output locations before commit.
        before=sha(source)
        expect_refusal(lambda:apply(approved,source));assert sha(source)==before
        elsewhere=root/'not-a-sibling'/'new.blend'
        expect_refusal(lambda:apply(approved,elsewhere));no_commit(elsewhere)
        sidecar=target.with_suffix('.branch.json');sidecar.write_text('reserved',encoding='ascii')
        try:expect_refusal(lambda:apply(approved,target));assert not target.exists() and sidecar.read_text()=='reserved'
        finally:sidecar.unlink()
        verified.append("original overwrite, non-sibling output and occupied receipt refused")
        receipt=apply(scope(folder=review,choices=override),target)
        assert Path(bpy.data.filepath)==source
        fixture_check();unchanged()
        assert receipt==json.loads(sidecar.read_text(encoding='utf-8'))
        assert receipt['source_sha256']==sha(source) and receipt['output_sha256']==sha(target)
        reverse=receipt['reverse']
        assert {k:len(reverse[k]) for k in ('images','groups','materials','slots')}=={'images':1,'groups':2,'materials':1,'slots':1}
        load(target)
        v,b,t=[graph(bpy.data.objects[n]) for n in ["Atlas Vessel","Atlas Beacon","Museum Twin"]]
        assert bpy.data.objects['Atlas Vessel'].data==bpy.data.objects['Museum Twin'].data
        assert all(x!=y for x,y in zip(v[:4],t[:4]))
        assert b[1:4]==t[1:4] and relative(v[3])=='replacement/review/supplier-b/BaseColor.png'
        assert relative(t[3])=='source/BaseColor.png' and relative(b[4][0])=='source/Inlay.<UDIM>.png'
        assert bpy.data.objects['Atlas Vessel'].material_slots[0].link=='OBJECT'
        i=reverse['images'][0];assert i['original']==t[3].name and i['copy']==v[3].name
        assert i['old_path']=='source/BaseColor.png' and i['new_path']=='replacement/review/supplier-b/BaseColor.png'
        assert i['old_sha256']=={'BaseColor.png':sha(root/i['old_path'])}
        assert i['new_sha256']=={'BaseColor.png':sha(root/i['new_path'])}
        verified.append("approved object applied once; reopen shows only vessel shader path isolated (mesh still shared)")
        # Demonstrate reverse mapping on this disposable, reopened branch: restore
        # only recorded slots, do not delete any datablock or touch original bytes.
        for sl in reverse['slots']:
            slot=bpy.data.objects[sl['object']].material_slots[sl['slot']]
            assert slot.material.name==sl['new_material']
            slot.link=sl['original_link']
            if slot.material!=bpy.data.materials.get(sl['original_material']):
                slot.material=bpy.data.materials[sl['original_material']]
        fixture_check();unchanged()
        verified.append("receipt maps original/copy groups, images, slots and hashes; restored slot reaches original graph")
        load(source);fixture_check()
        col=scope('COLLECTION')
        assert col['ok'] and {r['status'] for r in col['images']}=={'READY'}
        assert rows(col)['Stoneware Surface']['other_objects']==['Museum Twin']
        assert rows(col)['Beacon Inlay']['tiles']==[1001,1002]
        cp=root/'collection branch.blend'
        rec=apply(col,cp);unchanged();load(cp)
        v,b,t=[graph(bpy.data.objects[n]) for n in ["Atlas Vessel","Atlas Beacon","Museum Twin"]]
        assert v[1:4]==b[1:4] and v[1]!=t[1] and relative(t[3])=='source/BaseColor.png'
        assert relative(v[3])=='replacement/ready/BaseColor.png' and relative(b[4][0])=='replacement/ready/Inlay.<UDIM>.png'
        assert sorted(t.number for t in b[4][0].tiles)==[1001,1002] and tuple(b[4][0].size)==(256,256)
        assert len(rec['reverse']['slots'])==2 and len(rec['reverse']['groups'])==len(rec['reverse']['images'])==2
        repeats=scope('COLLECTION');assert not repeats['ok'] and {r['status'] for r in repeats['images']}=={'UNCHANGED'}
        repeat=root/'branch-of-branch.blend'
        expect_refusal(lambda:apply(repeats,repeat));no_commit(repeat)
        verified.append("collection shares one changed subgraph, complete tiles reopen, unselected twin stays original")
        verified.append("repeat operation on reopened ready branch reports UNCHANGED and creates no duplicate")
        load(source);fixture_check();unchanged()
        verified.append("original blend plus all source and candidate PNG bytes unchanged after every test")
        report={'blender':bpy.app.version_string,'result':'pass','source_sha256':sha(source),
                'checked_texture_files':len(durable)-1,'verified':verified}
        if args.report:
            args.report.parent.mkdir(parents=True,exist_ok=True)
            with args.report.open('x',encoding='utf-8') as o:o.write(json.dumps(report,indent=2)+'\n')
        print(json.dumps(report,indent=2))


if __name__=='__main__':execute()
