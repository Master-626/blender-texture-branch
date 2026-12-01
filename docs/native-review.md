# Inside the native review studio

In Blender 4.5 LTS install the release extension ZIP using **Edit → Preferences → Get Extensions → menu → Install from Disk**, then enable Texture Branch. The panel lives in **3D Viewport → Sidebar (N) → Texture Branch**. It does not open a browser.

## A manual review with the Atlas example

1. Extract **the whole** Atlas directory and open its saved, clean `source.blend`. Do not discard any external PNGs. Select **Atlas Vessel** and choose **Object → Active** in the panel. Alternatively, search the object directly. For a collection review, choose **Collection**, then search for **Expedition Assets**.
2. Point **Folder** at `//replacement/review` and press **Review textures**. In the vessel review, **Stoneware Surface** has two same-name candidates. Small thumbnails show their actual image content. Check the supplier subdirectory as well as the thumbnail: the filename alone does not identify a finish.
3. Select the image row to inspect its source, in-scope objects, other object users and shader node paths. Choose the file under **supplier-a** for the clay finish. **Clear explicit choice** returns to the unresolved review. Other objects listed here are an impact warning, not permission to change them.
4. **Write branch copy** is unavailable while blockers remain. For the collection, the review catalog is also missing a required UDIM tile; choosing a supplier alone cannot fix it. Change the folder to `//replacement/ready` and review again. The separate `//replacement/missing` catalog exercises a missing-candidate failure.
5. Enter a **new sibling .blend filename** or accept the suggested name. Write the copy and keep its adjacent `.branch.json`. A fresh review is compared with the approved fingerprint at apply time. Nothing needs to be undone in the open original: the worker writes a separate scene, and an existing output is never overwritten.
6. Open the output copy yourself to inspect the branched material. To return to the starting point use the preserved original project and original textures. The receipt identifies original/copy image paths, datablocks and slots; it is not a packed asset archive or a one-click merge. Keep referenced external files in place. For a clean re-run, use the original and a fresh sibling filename, not an edited generated branch.

The panel stores its review on the WindowManager, not on the scene. Loading a new file starts a fresh review. It never silently replaces a same-name candidate or builds missing UDIM tiles.

## Media provenance and reproduction

The native overview, approved state, handoff screenshot and silent recording were captured by **Blender's own framebuffer screenshot operator** in a visible Blender 4.5.16 window opening the original Atlas geometry. The scripted walkthrough calls the same registered operators as the panel; it is not a hand-operated demonstration or a web mockup. It reviews the vessel, chooses supplier-a, writes the sibling copy and checks that the original remains open and clean. No desktop capture, third-party textures, personal scenes or other windows are involved.

In the source checkout, copy `examples/atlas` as a complete folder to a **fresh directory outside the repository**, preserving relative paths. The recorder refuses the repository original and existing outputs. From the checkout, run the following commands, using actual absolute paths for the fresh directories and your Blender executable in place of `blender`. It requires a working graphical display. On the inspected workstation the recording window was 1500×940; allow material-preview shaders to compile before recording.

```sh
blender --factory-startup --disable-autoexec --window-geometry 10 10 1500 940 \
  /scratch/atlas/source.blend --python-exit-code 2 --python scripts/record_native.py -- \
  --frames /scratch/frames --media /scratch/media
python scripts/encode_capture.py /scratch/frames /scratch/media/walkthrough.mp4

blender -b --factory-startup --disable-autoexec /scratch/atlas/source.blend \
  --python-exit-code 2 --python scripts/camera_plate.py -- --out /scratch/media/original.png
blender -b --factory-startup --disable-autoexec /scratch/atlas/Vessel.clay.blend \
  --python-exit-code 2 --python scripts/camera_plate.py -- --out /scratch/media/branched.png
```

The encoder uses a local ffmpeg executable or the Python `imageio-ffmpeg` package (tested 0.6.0); each live frame's timestamp comes from `timing.csv`. It decodes the resulting H.264 video as a validation step. Startup and shader warm-up are not part of the 20-second walkthrough. Hardware, fonts, rendering times and presentation media bytes can differ between machines. For the cover, place the matching live branch render in `docs/media/branched.png`, install Playwright/Chromium, and run `python scripts/make_cover.py --out /scratch/media/cover.png`. An installed compatible Chromium binary may be supplied using `TEXTURE_BRANCH_CHROMIUM`. See `cover-template.html` for the editable composition.
