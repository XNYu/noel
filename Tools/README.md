# Tools

这个目录既是素材生成入口，也是验证脚本库。默认构建只调用下面“构建核心”和“验证”里的脚本；其余文件是分阶段迭代留下的研究脚本，保留用于复现当时的视觉方案，不参与 `make app` / `make check`。

## 构建核心

| 文件 | 作用 |
| --- | --- |
| `sculpt.py` | 通过 Blender 生成并导出 `Art/Noel.blend`、`Art/Noel.mesh`、`Art/CatBind.metal` |
| `forms.py`、`foliage.py`、`kitten.py`、`cat_rig.py`、`presents.py`、`daily.py`、`painted.py` | 模型、分层枝簇、猫、绑定、底座礼物、每日挂件的模块 |
| `matte.py`、`scene.py`、`music.py` | 原画模式的分层、Blender 场景和早期音乐合成 |
| `board.py` + `Noel.template.html` | 生成离线想法手册 `Noel.html` |
| `verify.py` | `make check` 末尾的素材与像素校验 |

## 验证

- `TurnProof.swift`、`CatContactCheck.swift`：多角度、发条灯光、猫的接触与碰撞检查。
- `CatMotionCheck.swift`、`OrnamentCheck.swift`、`DragCheck.swift`、`DailyCheck.swift`：纯逻辑检查，由 `make motion-check` 编译运行。
- `DailyDesktop.swift`、`GiftPickerMock.swift`：完整交互流程和礼物选择的桌面检查；`daily-desktop` 需要已登录的图形桌面。
- `StudyStage.py`、`SkeletonScene.py`、`SkeletonAudit.py`、`StageProof.py`、`StudyClearance.py`、`SkeletonPreview.py`：`make skeleton*` 使用的骨架研究流程。
- `PoseLayoutCheck.py`：比较 Swift `ScenePose` 与 Metal `Pose` 的 float4 字段顺序，防止两侧布局悄悄漂移。
- `PartIDCheck.py`：比较 `Sources/PartIDs.swift` 与 `Sources/PartIDs.metal` 的常量表，保证交互和 shader 使用同一套部件编号。

## 阶段研究

`Face*`、`Flow*`、`Refined*`、`Skin*` 是围绕猫脸、毛发和着色做的分阶段研究流程，各自带有 Markdown 说明；它们不在默认构建中，依赖 Blender，可能引用已删除的中间文件。需要复现某次迭代时再单独运行，不要把其中的路径假设当成通用构建接口。`Rhythm*` 属于声音与节奏方向的实验，当前静音原型不加载它。

## 约定

- Blender 路径默认是 `/Applications/Blender.app/Contents/MacOS/Blender`，可用 `BLENDER=/path/to/blender make ...` 覆盖。
- Python 工具依赖由 `Tools/requirements.txt` 固定版本，`make` 通过 `uv --with-requirements` 使用它。
- `Art/Model.metallib` 与 `Art/CatContacts.metallib` 是预编译 shader 回退库；本机有 Metal Toolchain 时会在构建时重新编译，缺失工具链且源码哈希匹配时 Makefile 直接使用它们。修改 shader 后请运行 `make prebuilt-shaders`（需要可用工具链）刷新，若哈希不匹配则必须安装工具链。
- 脚本输出写入 `build/` 或 `Art/`、`Preview/`；新增入口时请同时更新 `Makefile` 和根目录 `README.md`。
- 研究脚本尽量使用仓库根目录的相对路径，不要在脚本里写死 `/Users/...`。
