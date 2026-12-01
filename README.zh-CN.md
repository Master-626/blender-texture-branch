# Blender Texture Branch · 局部纹理分支

[English](README.md) · [项目主页](https://master-626.github.io/blender-texture-branch/) · [扩展、示例和源码下载](https://github.com/Master-626/blender-texture-branch/releases/tag/v0.1.0) · [Blender 操作实录](https://master-626.github.io/blender-texture-branch/media/walkthrough.mp4)

![真实 Blender 界面的项目封面](docs/media/cover.png)

只给产品的一只花器换上另一家供应商的纹理，为什么旁边的展品也变了？两个对象可以共享网格、材质、嵌套节点组和同一个图像。这个扩展先列出使用者、候选目录和缺失项，再把获批的改变写到**新的同目录 .blend**；原场景和原图不被改写。它不是全场景找图，也不是一键生成材质。

## 在 Blender 里用

1. 安装 Blender 4.5 LTS（实际验收版本 4.5.16）。从 Release 下载 `texture_branch-0.1.0.zip`，在首选项 → 获取扩展 → 菜单 → 从磁盘安装中选择并启用。源码和示例 ZIP 不能当扩展安装。
2. 解压 `atlas-fixture-0.1.0.zip`，保留贴图目录，打开 `atlas/source.blend`。3D 视图按 **N**，打开 **Texture Branch** 页签。
3. 选择 **Atlas Vessel**，以对象为范围，候选根目录填 `//replacement/review`，点击 **Review textures**。`BaseColor.png` 来自两家供应商；界面列出另一使用者 **Museum Twin**，由你比较并明确选定候选，不自动猜。
4. 写出一个不存在的同级文件，如 `//atlas-client.blend`，再打开。花器改用新贴图，未选中的展品仍用原图。旁边的 `.branch.json` 留下图像、节点组、材质和槽位的正反向关系。
5. 再以集合 **Expedition Assets** 试验：同一 review 目录缺少灯标的 UDIM 1002，必须停止，不能只用 1001 凑数。改用 `//replacement/ready` 后重新检查，可生成完整的集合分支。

## 自动化与回退

在源码包根目录，将 Blender 加入 PATH。脚本仅读取明确选择的可信场景。Python 3.11+ 可独立核对发行回执。

```bash
blender -b --factory-startup --disable-autoexec examples/atlas/source.blend --python-exit-code 1 --python scripts/branch.py -- plan --scope OBJECT --name "Atlas Vessel" --root examples/atlas/replacement/ready --out review.json
blender -b --factory-startup --disable-autoexec examples/atlas/source.blend --python-exit-code 1 --python scripts/branch.py -- apply --plan review.json --out examples/atlas/atlas-client.blend
python scripts/receipt.py examples/atlas/atlas-client.branch.json --restore-as examples/atlas/restored.blend
```

后台可在 plan 时用 `--choices choices.json` 指明“图像 datablock 名 → 检查结果里列出的候选绝对路径”。检查有阻塞仍会保存诊断 JSON，进程返回非零。换一个新文件名重做检查，不编辑指纹绕过校验。回退是核对源与分支后，把尚存的原件逐字节复制成新的同目录文件，并不重造遗失的贴图。实际项目的计划可能包含工作站路径，不宜不经审查直接公开。

**范围：**已保存的本地网格材质、Image/Environment Texture 和嵌套着色节点组。重名、缺图、UDIM 不全及不支持的链接/实例上下文会明确提示。输出仍使用外部贴图，交接时须保持相对目录。不会给所有对象切换 LOD，不生成新贴图，也不改写源场景。

[架构和验收](docs/IMPLEMENTATION.md) · [失败与恢复说明](docs/RECOVERY.md) · [真实样例来源及许可](LICENSE-ASSETS.md)。软件和原创样例按 GPL-3.0-or-later 发行；开发和说明有 AI 辅助，截图及视频来自实际 Blender。
