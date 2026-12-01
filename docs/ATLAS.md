# Atlas Kiln: a scene with a known answer

Open `examples/atlas/source.blend` with the rest of the example directory intact.
The three plinths are part of the test: the blue vessel on the left and the
blue **Museum Twin** on the right use the **same mesh, material, two nested
shader groups, and external image**. The stepped **Atlas Beacon** in the middle
uses a different mesh/material but the same nested glaze group, plus a tiled
inlay with two real 256 × 256 PNGs (1001, 1002). The plinths, lights and camera
are presentation props, not part of the target collection.

| Scope | Replacement folder (relative to the scene) | What the review must say |
|---|---|---|
| Object: Atlas Vessel | `replacement/review` | Two suppliers have BaseColor.png; choose one explicitly. Museum Twin and Atlas Beacon also reach the old image. |
| Collection: Expedition Assets | `replacement/review` | Vessel + Beacon are in scope; Museum Twin is not. BaseColor is ambiguous and the inlay lacks tile 1002. Resolving the filename alone does not make the tiles complete. |
| Object: Atlas Vessel | `replacement/missing` | No replacement image, not a proposal to drop the old one. |
| Collection: Expedition Assets | `replacement/ready` | Both required images resolve, including both inlay tiles. The left vessel changes to warm clay, the middle beacon changes its inlay, and the right twin keeps its blue glaze. |

**To verify without the UI:** run these commands from the source checkout
with Blender 4.5 on PATH. Use a fresh directory for generated data/plates.

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/check_atlas.py
blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/make_atlas.py -- --out rebuilt-atlas
blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/render_atlas.py -- --out gallery-plates
```

The test uses disposable copies. It opens the original and both object/collection
branches in real Blender, walks the shader graph again, checks the reverse
receipt against restored slots, rejects corrupt/stale input, and verifies the
original scene and every delivered texture hash are unchanged. Add
`-- --report NEW_FILE.json` to the first command to keep a machine-readable receipt.
The optional camera plates compare a **collection** branch, not the single-object
GUI walkthrough. No generated project uses external geometry, HDRIs, fonts or
sample downloads. Blender's native save format has session-dependent metadata:
regeneration reproduces the designed scene and image values, not a promise of
identical .blend bytes. Distribution hashes identify the exact shipped file.

中文提示：左边的瓶子和右边的博物馆对照件共享网格、材质、两层节点组和图像。中间展品还使用
1001、1002 两块 UDIM。先按对象预览同名候选，再按集合检查缺瓦片；换成完整的 ready 目录后输出到新场景。
切勿把「找到了同名图片」当作「全部瓦片完整」。右边的对照件不属于目标集合，重新打开分支后仍应保持蓝色。
