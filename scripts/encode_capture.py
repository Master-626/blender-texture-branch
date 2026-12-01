"""Encode timestamped native Blender frames into a silent, web-playable H.264 movie."""
import argparse,csv,shutil,subprocess,tempfile
from pathlib import Path

def encode(frames,output):
    frames=frames.resolve(); output=output.resolve()
    with (frames/"timing.csv").open(encoding="utf-8") as f: data=list(csv.DictReader(f))
    if len(data)<12:raise ValueError("Capture contains too few native frames.")
    ff=shutil.which("ffmpeg")
    if not ff:
        import imageio_ffmpeg
        ff=imageio_ffmpeg.get_ffmpeg_exe()
    lines=["ffconcat version 1.0"]
    for i,row in enumerate(data):
        file=frames/row["file"]
        if file.parent!=frames or not file.is_file():raise ValueError("Invalid native frames.")
        duration=(float(data[i+1]["seconds"])-float(row["seconds"])) if i<len(data)-1 else .2
        lines.extend(["file '"+file.name+"'","duration %.4f"%duration])
    lines.append("file '"+data[-1]["file"]+"'")
    listing=frames/"timestamps.ffconcat";listing.write_text("\n".join(lines)+"\n",encoding="utf-8")
    output.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run([ff,"-v","error","-y","-safe","1","-f","concat","-i",str(listing),"-vf","fps=15,pad=ceil(iw/2)*2:ceil(ih/2)*2","-an","-c:v","libx264","-crf","20","-threads","3","-pix_fmt","yuv420p","-movflags","+faststart",str(output)],check=True)
    subprocess.run([ff,"-v","error","-i",str(output),"-f","null","-"],check=True)
    print("Validated",len(data),"native frames /",data[-1]["seconds"],"seconds",output.name)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("frames",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();encode(a.frames,a.output)
