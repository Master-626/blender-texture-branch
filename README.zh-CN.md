# Blender Texture Branch · 局部纹理分支

[English](README.md) · [项目主页](https://master-626.github.io/blender-texture-branch/) · [扩展、示例和源码下载](https://github.com/Master-626/blender-texture-branch/releases/tag/v0.1.0) · [Blender 操作实录](https://master-626.github.io/blender-texture-branch/media/walkthrough.mp4)

![真实 Blender 界面的项目封面](docs/media/cover.png)

为一个对象或集合更换贴图，同时保留其他共享材质对象的外观。Texture Branch 列出图像使用者、候选目录和缺失项，让你明确选择供应商，再复制受影响的着色节点链，将结果写到**新的同目录 `.blend`** 和 `.branch.json` 回执；原场景和原图不被改写。

场景检查与分支需要 Blender 4.5 LTS；回执验证、原件恢复和纯 Python 测试可在 Python 3.11+ 中独立运行。扩展和回执工具没有新增运行时依赖。写出分支或恢复文件需要支持硬链接的可写目录；贴图仍为外部文件，交接时保留目录结构。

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
python scripts/receipt.py examples/atlas/atlas-client.branch.json
python scripts/receipt.py examples/atlas/atlas-client.branch.json --restore-as examples/atlas/restored.blend --json
```

后台可在 plan 时用 `--choices choices.json` 指明“图像 datablock 名 → 检查结果里列出的候选绝对路径”。检查有阻塞仍会保存诊断 JSON，进程返回非零。换一个新文件名重做检查，不编辑指纹绕过校验。回退是核对源与分支后，把尚存的原件逐字节复制成新的同目录文件，并不重造遗失的贴图。实际项目的计划可能包含工作站路径，不宜不经审查直接公开。

新增 `--json`：成功时输出一个 JSON 对象，含验证状态、源文件与分支文件名及 SHA-256、恢复文件名 `restored_as`（未恢复时为 `null`）；默认文字输出不变。成功退出码为 `0`，验证或恢复失败为 `1`，参数错误为 `2`。失败信息写入 stderr，不输出成功 JSON。回执必须是整数 `schema: 1` 的 JSON 对象；重复键和不支持的版本会被拒绝。验证只检查两个场景文件的字节，不检查外部贴图，也不提供签名认证。

**范围：**已保存的本地网格材质、Image/Environment Texture 和嵌套着色节点组。重名、缺图、UDIM 不全及不支持的链接/实例上下文会明确提示。输出仍使用外部贴图，交接时须保持相对目录。不会给所有对象切换 LOD，不生成新贴图，也不改写源场景。

## 开发检查（无需 Blender）

在 Python 3.11+ 的虚拟环境中，从仓库根目录执行：

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pytest -q
```

安装开发工具后可离线运行。测试使用临时合成文件和最小 `bpy` 替身，覆盖回执、恢复、计划校验、候选与 UDIM 安全检查、CLI 和可复现打包。真实符号链接测试仅在系统无法创建链接时明确跳过。

新增 CI 在 push 与 pull request 时用 Python 3.11 在 Linux、Windows 上执行检查，不安装 Blender。已有 Blender 发行验收工作流保持独立，纯 Python 测试不替代真实 Blender 验收。完整发行打包需要 `release-files.txt` 中列出的媒体资源，纯 Python 测试不依赖这些资源。

[架构和验收](docs/IMPLEMENTATION.md) · [失败与恢复说明](docs/RECOVERY.md) · [真实样例来源及许可](LICENSE-ASSETS.md)。软件和原创样例按 GPL-3.0-or-later 发行；开发和说明有 AI 辅助，截图及视频来自实际 Blender。
