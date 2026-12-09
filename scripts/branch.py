"""Run inside trusted Blender: blender -b --disable-autoexec SCENE --python-exit-code 1 --python scripts/branch.py -- plan ..."""
import argparse
import json
import sys
from pathlib import Path
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from texture_branch import core

def load(file):
    def uniq(pairs):
        result={}
        for k,v in pairs:
            if k in result:raise ValueError("Duplicate JSON key: "+k)
            result[k]=v
        return result
    return json.loads(Path(file).read_text(encoding="utf-8-sig"),object_pairs_hook=uniq)

def main(argv):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    review=sub.add_parser("plan",help="Write the full review, including unresolved cases")
    review.add_argument("--scope",choices=["OBJECT","COLLECTION"],required=True)
    review.add_argument("--name",required=True)
    review.add_argument("--root",required=True,type=Path)
    review.add_argument("--choices",type=Path,help="JSON of image names to exact absolute candidate paths")
    review.add_argument("--out",required=True,type=Path,help="New review JSON (local; contains paths)")
    apply=sub.add_parser("apply",help="Revalidate a complete review and branch into a new .blend")
    apply.add_argument("--plan",type=Path,required=True)
    apply.add_argument("--out",type=Path,required=True)
    a=p.parse_args(argv)
    if a.command=="plan":
        d=core.plan(a.scope,a.name,str(a.root.resolve()),load(a.choices) if a.choices else None)
        if a.out.suffix.lower()!=".json": raise ValueError("Use a new .json review filename.")
        with a.out.open("x",encoding="utf-8",newline="\n") as stream:
            json.dump(d,stream,ensure_ascii=False,indent=2,sort_keys=True)
            stream.write("\n")
        print("REVIEW", "READY" if d["ok"] else "BLOCKED", d["fingerprint"],len(d["images"]),"images")
        for row in d["images"]:print("  ",row["image"],row["status"],"peers:",", ".join(row["other_objects"]) or "none")
        if not d["ok"]:
            raise ValueError("Review written; cannot apply: "+"; ".join(d["blockers"]))
    else:
        # Preserve the final path component so core.apply can reject symlinks.
        d=core.apply(load(a.plan),str(a.out.absolute()))
        print("BRANCH WRITTEN", d["output"],d["output_sha256"],"receipt:",a.out.with_suffix(".branch.json").name)

if __name__=="__main__":
    if not bpy.app.background or "--" not in sys.argv:
        raise ValueError("Use Blender's background invocation with -- followed by the command.")
    main(sys.argv[sys.argv.index("--")+1:])
