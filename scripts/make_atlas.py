"""Author the Atlas Kiln fixture from geometry and pixel formulas, entirely offline.

blender -b -noaudio --factory-startup --disable-autoexec --python-exit-code 1 \
    --python scripts/make_atlas.py -- --out /new/path/atlas
"""
import argparse
import math
from pathlib import Path
import struct
import sys
import zlib

import bpy
from mathutils import Vector


def png(path, palette, motif, size=256):
    """Original seamless ceramic transfer: rings, woven diamonds and slip grain."""
    paper, ink, accent = palette
    scan = bytearray()
    for y in range(size):
        scan.append(0)  # PNG row filter
        v = (size - y - .5) / size
        for x in range(size):
            u = (x + .5) / size
            f = .20 + .45 * (1 + math.cos(2 * math.pi * v)) / 2
            base = tuple(int(a * (1-f) + b * f) for a,b in zip(paper, ink))
            if (0.14 < v < .16 or .82 < v < .86 or .94 < v < .97):
                base = accent
            if .28 < v < .69:
                # Repeating diamonds, offset on every second row.
                band = int(v*16)
                localx = abs(((u*(14 if motif==0 else 10) + (band % 2)/2) % 1) - .5)
                localy = abs((v*16 % 1)-.5)
                if .36 < localx + localy < .49: base = paper
                elif localx + localy < .19: base = accent
                else: base = ink
            if .18 < v < .25 and int((u*54 + v*90) % 2) == 0: base = ink
            salt = ((x*17 + y*31 + (x*y)%71) % 9) - 4
            scan.extend(max(0,min(255,c+salt)) for c in base)
    def chunk(t,b):
        return struct.pack(">I",len(b))+t+b+struct.pack(">I",zlib.crc32(t+b)&0xffffffff)
    payload=b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",size,size,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(scan,9))+chunk(b"IEND",b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def group(name, image=None, child=None):
    tree=bpy.data.node_groups.new(name,'ShaderNodeTree')
    tree.interface.new_socket(name="Glaze",in_out='OUTPUT',socket_type='NodeSocketColor')
    out=tree.nodes.new("NodeGroupOutput");out.location=(160,0)
    if image:
        node=tree.nodes.new("ShaderNodeTexImage");node.image=image;node.label="Original hand-coded transfer"
        uv=tree.nodes.new("ShaderNodeTexCoord");uv.location=(-580,0)
        tree.links.new(uv.outputs["UV"],node.inputs["Vector"])
    else:
        node=tree.nodes.new("ShaderNodeGroup"); node.node_tree=child
    node.location=(-160,0)
    tree.links.new(node.outputs[0],out.inputs["Glaze"])
    return tree


def glaze(name, g, diffuse, inlay=None):
    mat=bpy.data.materials.new(name);mat.diffuse_color=(*diffuse,1);mat.use_nodes=True
    nt=mat.node_tree
    bs=nt.nodes.get("Principled BSDF");bs.inputs["Roughness"].default_value=.30
    bs.inputs["Metallic"].default_value=.10
    node=nt.nodes.new("ShaderNodeGroup");node.node_tree=g;node.location=(-530,120)
    color=node.outputs[0]
    if inlay:
        tile=nt.nodes.new("ShaderNodeTexImage");tile.image=inlay;tile.location=(-560,-200)
        mix=nt.nodes.new("ShaderNodeMixRGB");mix.location=(-220,40)
        mix.inputs[0].default_value=.79;nt.links.new(color,mix.inputs[1]);nt.links.new(tile.outputs[0],mix.inputs[2])
        color=mix.outputs[0]
    nt.links.new(color,bs.inputs["Base Color"])
    return mat


def revolve(name, profile, n=72, tiles=1):
    verts=[];faces=[];peruv=[]
    zmax=max(z for z,r in profile)
    for z,r in profile:
        for i in range(n):
            a=2*math.pi*i/n
            verts.append((r*math.cos(a),r*math.sin(a),z))
    for j in range(len(profile)-1):
        for i in range(n):
            k=(i+1)%n
            faces.append((j*n+i,j*n+k,(j+1)*n+k,(j+1)*n+i))
            a,b=i/n*tiles,(i+1)/n*tiles
            lo,hi=profile[j][0]/zmax,profile[j+1][0]/zmax
            peruv.append(((a,lo),(b,lo),(b,hi),(a,hi)))
    faces += [tuple(range(n-1,-1,-1)),tuple((len(profile)-1)*n+i for i in range(n))]
    peruv += [tuple((.04,.04) for _ in range(n)),tuple((.93,.93) for _ in range(n))]
    mesh=bpy.data.meshes.new(name);mesh.from_pydata(verts,[],faces);mesh.update()
    layer=mesh.uv_layers.new(name="Atlas wrap")
    for poly,uvs in zip(mesh.polygons,peruv):
        poly.use_smooth=len(poly.vertices)==4
        for loop,uv in zip(poly.loop_indices,uvs): layer.data[loop].uv=uv
    return mesh


def aim(obj,point):
    obj.rotation_euler=(Vector(point)-obj.location).to_track_quat('-Z','Y').to_euler()


def create(out):
    if out.exists() and any(out.iterdir()):
        raise ValueError("Choose a new or empty directory; the fixture builder never overwrites.")
    out.mkdir(parents=True,exist_ok=True)
    blue=((175,221,218),(26,73,94),(226,185,100))
    clay=((246,208,164),(143,62,46),(255,220,116))
    pine=((186,229,194),(33,103,84),(229,194,106))
    mauve=((228,197,225),(97,74,117),(239,173,121))
    for prefix,pals in [("source",(blue,pine,mauve)),("replacement/ready",(clay,mauve,pine))]:
        for i,(name,p) in enumerate(zip(["BaseColor.png","Inlay.1001.png","Inlay.1002.png"],pals)):
            png(out/prefix/name,p,i%2)
    for p,pal in [("supplier-a/BaseColor.png",clay),("supplier-b/BaseColor.png",pine),("Inlay.1001.png",mauve)]:
        png(out/"replacement/review"/p,pal,0)
    (out/"replacement/missing").mkdir()
    (out/"replacement/missing/README.txt").write_text("Intentionally empty image catalog for a missing-candidate test.\n",encoding="ascii")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    stage=bpy.data.collections.new("Gallery Set");scene.collection.children.link(stage)
    assets=bpy.data.collections.new("Expedition Assets");scene.collection.children.link(assets)
    peer=bpy.data.collections.new("Reference Originals");scene.collection.children.link(peer)
    img=bpy.data.images.load(str(out/"source/BaseColor.png"));img.name="Stoneware Surface";img.filepath="//source/BaseColor.png"
    udim=bpy.data.images.load(str(out/"source/Inlay.1001.png"));udim.name="Beacon Inlay"
    udim.source="TILED";udim.filepath="//source/Inlay.<UDIM>.png"
    if not any(t.number==1002 for t in udim.tiles): udim.tiles.new(1002)
    stamp=group("Atlas • printed slip",image=img)
    nested=group("Atlas • shared glaze",child=stamp)
    ceramic=glaze("Atlas • blue stoneware",nested,(.09,.34,.42))
    enamel=glaze("Atlas • tiled enamel",nested,(.31,.55,.36),inlay=udim)
    body=revolve("Atlas • wheel-thrown body",[(0,.47),(.065,.51),(.15,.51),(.25,.63),(.48,.73),(.86,.79),(1.17,.75),(1.43,.62),(1.65,.36),(1.75,.32),(1.92,.33),(1.94,.39),(2.02,.39),(2.04,.30),(1.95,.27),(1.68,.22),(1.60,.08)])
    body.materials.append(ceramic)
    tower=revolve("Atlas • stepped lantern",[(0,.43),(.08,.53),(.18,.54),(.24,.47),(.29,.40),(.43,.41),(.48,.58),(1.52,.52),(1.61,.47),(1.67,.51),(1.78,.50),(1.85,.38),(2.00,.29),(2.21,.15),(2.30,.08)],tiles=2)
    tower.materials.append(enamel)
    def specimen(name,mesh,collection,position):
        ob=bpy.data.objects.new(name,mesh);collection.objects.link(ob);ob.location=position;return ob
    vessel=specimen("Atlas Vessel",body,assets,(-1.64,-.30,.30))
    beacon=specimen("Atlas Beacon",tower,assets,(0,.49,.32))
    twin=specimen("Museum Twin",body,peer,(1.66,-.13,.30))
    # Presentation props are out of scope of the test collection.
    ped=bpy.data.materials.new("Gallery • honed basalt");ped.diffuse_color=(.073,.108,.13,1)
    floor=bpy.data.materials.new("Gallery • slate sweep");floor.diffuse_color=(.16,.22,.24,1)
    for o in [vessel,beacon,twin]:
        plinth=revolve("Gallery • pedestal",[(0,.83),(.035,.86),(.08,.86),(.12,.83),(.25,.82),(.29,.78)])
        plinth.materials.append(ped);specimen("Plinth / "+o.name,plinth,stage,(o.location.x,o.location.y,0))
    mesh=bpy.data.meshes.new("Gallery • ground");mesh.from_pydata([(-200,-200,-.005),(200,-200,-.005),(200,200,-.005),(-200,200,-.005)],[],[(0,1,2,3)]);mesh.materials.append(floor)
    specimen("Studio sweep",mesh,stage,(0,0,0))
    world=bpy.data.worlds.new("Atlas • sky");world.use_nodes=True;world.node_tree.nodes['Background'].inputs["Color"].default_value=(.35,.46,.52,1);world.node_tree.nodes['Background'].inputs["Strength"].default_value=.55;scene.world=world
    for name,loc,energy,size,col in [("Key softbox",(-3,-4,6),760,5,(1,.88,.73)),("Cool fill",(4,-2,4),470,4,(.76,.91,1)),("Rim",(0,4,5),1050,3,(1,.82,.65))]:
        light=bpy.data.lights.new(name,'AREA');light.energy=energy;light.shape='DISK';light.size=size;light.color=col
        obj=specimen(name,light,stage,loc);aim(obj,(0,0,1))
    camera=bpy.data.cameras.new("Atlas • product plate");cam=specimen("Gallery Camera",camera,stage,(4.8,-12.5,5.8));aim(cam,(0,0,1.2))
    camera.type='ORTHO';camera.ortho_scale=6.5;scene.camera=cam
    scene.render.engine='CYCLES';scene.cycles.samples=12;scene.cycles.use_denoising=True
    scene.render.resolution_x=1100;scene.render.resolution_y=650;scene.render.resolution_percentage=100
    scene.render.film_transparent=False
    bpy.context.view_layer.objects.active=vessel;vessel.select_set(True)
    for area in bpy.context.screen.areas:
        if area.type=='VIEW_3D':
            sp=area.spaces.active;sp.region_3d.view_rotation=cam.rotation_euler.to_quaternion()
            sp.region_3d.view_distance=8;sp.region_3d.view_location=(0,0,1.15);sp.region_3d.view_perspective='ORTHO'
            sp.overlay.show_floor=False;sp.overlay.show_extras=False;sp.overlay.show_axis_x=False;sp.overlay.show_axis_y=False
            sp.shading.color_type='MATERIAL';sp.shading.light='STUDIO';sp.shading.show_shadows=True
    scene['fixture']='Atlas Kiln — original procedural geometry, synthetic images; no third-party assets.'
    # Factory Shading workspace includes a file browser whose default folder
    # is the author's private Documents folder on Windows. Set a portable
    # folder before saving this redistributable scene, including unused bytes.
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type=='FILE_BROWSER' and space.params:
                    space.params.directory=b"//"+b"a"*250
                    space.params.directory=b"//"
    bpy.context.preferences.filepaths.save_version=0
    dest=out/"source.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(dest), compress=False, relative_remap=False)
    print("ATLAS_FIXTURE_READY",dest.name)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, required=True)
    create(ap.parse_args(sys.argv[sys.argv.index('--')+1:]).out.resolve())
