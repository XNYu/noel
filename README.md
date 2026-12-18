# Noël · 吵不醒的猫

A sleepy cat under a little Christmas tree, living on your macOS desktop. Download: <https://noel.nan.it.com> · [Releases](https://github.com/XNYu/noel/releases)

## 应用

应用界面统一使用英文。右键和菜单栏共用五个入口：`Gifts`（礼物与进度）、`Cat`（动作与花色）、`Appearance`（模型、灯光和尺寸）、`Position`（置顶与位置）、`Quit Noël`。子菜单按当前模式显示可用操作；原画模式不显示礼物和猫咪操作。

双击 `Xmas.app`。默认在桌面右下角置顶显示，静音启动。若找不到摆件，在菜单栏的树形图标选择`Position → Center on Screen`，或再次双击应用。

- 左右拖动树冠旋转模型，双击树冠转回正面。拖动木底座或按住 Option 拖动任意部位移动摆件，松手后自动记住位置。
- 猫平时趴着睡觉，胸腹轻微起伏。Mac 唤醒时打哈欠，安静时每隔约 2 到 4 分钟轻轻摇尾巴，动作结束就继续睡。右键`Cat`可选`Sleep`、`Yawn`、`Tail Swish`。
- 点猫咪会等概率随机打哈欠、继续睡或甩尾巴，动作结束后继续睡；播放期间的连续点击会被忽略，不会重启或中断动作。鼠标经过和拖动不触发动作。右键`Cat`仍可指定动作；`Cat → Coat`选择橘猫、三花猫、黑猫或奶牛猫，自动记住选择。
- 第一次启动会从 31 款挂件中随机收到 15 款，每款一件。30 个树枝挂点中有足够的位置同时挂满 15 件。礼物托盘首次自动出现，之后点底座任意礼物盒或选 `Gifts → Show Gift Tray` 打开；仅将鼠标移到树上不会展开。每屏最多显示 5 件，图标至少 44pt，左右滚动看全部收藏。
- 点托盘里未挂上的礼物，会自动挂到随机空位，优先选当前可见的位置；这一面没有空位时会转到有空位的一面。挂好后可直接拖动调整，也可点托盘里已挂的礼物，再点树枝圆点移动。拖到树的侧边停半秒会转向另一面，拖回托盘可收起挂件。已挂的款式在托盘里变淡，并带有金点。也可以在 `Gifts` 菜单或 VoiceOver 的自定动作里选择一个朝向。
- 托盘右侧和 `Gifts` 菜单都能撤销上一次摆放。右键 `Appearance → Show Gifts` 可控制礼物显示。应用未运行时也可以用 `open Xmas.app --args --gifts` 直接打开托盘。
- 收藏保存在当前 macOS 用户的 `~/Library/Application Support/Noël/daily.json`。重启保留同一批礼物和摆放位置。1.0 用户升级时保留原有的红袜、金鱼、雪花和摆放进度，再随机补足 15 款。`Gifts → Reset Gift Progress…` 会先备份旧收藏，再重新抽取 15 款。
- 点红球或铃铛让它独立摆动。拖动底座时树冠会跟着晃。点发条时发条本身转两圈，并等概率随机触发暖光、整棵树转一圈或礼物晃动，约三秒后结束；不播放声音。
- 安静时每隔约 2–4 分钟随机出现一次下雪、星光闪耀或金色微光。雪持续下 60 秒，树枝表面的白色积雪逐渐加厚；停雪后保留约 30 秒，再用 20 秒融化。星光连续闪耀 12 秒；金色微光持续 15 秒，在整棵树周围前后环绕，各自变速、上下游走，经过树后时被枝叶遮住。`Appearance → Effects` 可以关闭 `Automatic`，也可以单独预览三种效果。雪景允许继续点击、旋转和摆礼物，其他短特效会在操作时结束；隐藏、锁屏、休眠或启用「减少动态效果」时不播放，也不补播。
- 右键树身或点菜单栏的树形图标，切换大小、灯串呼吸和置顶，也可以复位或退出。
- 取消`Appearance → 3D Model`切回固定原画，原画不支持猫和挂件的独立互动。开启「减少动态效果」后停用自动动作，仍可手动旋转和换色。
- 屏幕休眠、锁屏、电脑切到后台或摆件被完全遮挡时停止绘制；低电量模式下降低空闲呼吸帧率。开启 VoiceOver 后，树和礼物托盘会暴露标签与自定动作。

双击 `Noel.html` 离线打开想法手册。点击标题编辑备注，按主题、阶段或状态筛选；头像仅用于预览。进度手动维护，存储在当前浏览器中，不自动读取应用或开发进度。换浏览器、移动文件或清理浏览数据前先导出 JSON 备份。`make board` 从模板和四张模型渲染重建单文件。

这是独立的 AppKit 桌面摆件，不从 WidgetKit 小组件库添加。应用在本机签名，不需要安装 Blender 或 Python 才能运行。

## 画面与工程

**三渲二模式**：`Art/Noel.blend` 是完整转台模型，不使用参考图贴图。`Tools/foliage.py` 生成分层枝簇，`Tools/kitten.py` 定义睡姿和表情。Blender 内的五档色阶材质用于看基本分色。桌面应用读取 `Art/Noel.mesh`，由预编译的 `Model.metallib` 实时完成阴影、笔触、轮廓、猫纹、金属高光和灯晕，因此 Blender F12 与最终成品不完全相同。构建时会把 `Sources/Model.metal` 及其包含文件编译成 metallib，运行时不编译 shader；若本机 Xcode 未安装 Metal Toolchain，Makefile 会在 shader 源码哈希一致时回退到仓库内的 `Art/Model.metallib`。修改 shader 后需安装工具链或通过 `METAL=`、`METALLIB=` 指定工具链，再运行 `make prebuilt-shaders` 更新回退库。`Preview/Noel.png`、`Preview/Turntable.png` 和 `Preview/Noel.mp4` 分别为正面、侧转和一圈匀速预览。`Preview/DesignVsModel.png` 和 `Preview/Kitten.png` 左边为设计图，右边为应用实际渲染。移动视角会改变光影，造型与原画有区别。

**完整版猫咪**：首次构建时，Blender 5.3 运行 `Tools/PawsRuntime.py`，从 `Art/Noel-Paws.blend` 导出睡姿和 26 号礼盒，将 `Art/Noel-Cozy.blend` 的哈欠适配到同一张皮面。`Tools/FrontFit.py` 按 `Art/Front.jpg` 的轮廓、五官和胡须线拟合睡姿；`Tools/Plush.py` 按原画投影短毛平涂的橘色条纹和奶油色脸、胸、爪，并让尾巴垂过礼盒边。生成的 `build/paws/Paws.mesh` 和 `Tools/FrontPaint.py` 去掉墨线后的原画毛色 `build/paws/PawsCoat.png` 随应用打包，正面看得到的皮毛逐像素取原画的短毛笔触。Swift 控制动作时钟和切换，Metal 在关键姿态间插值，实时计算呼吸、花色、毛流、阴影和点击区域，不播放视频。动作参考许可见 `Tools/RhythmLicense.txt`。

**部件编号**：部件编号集中在 `Sources/PartIDs.swift`，并由 `Sources/PartIDs.metal` 镜像给 shader；`make logic-check` 检查两份表以及 `ScenePose`/`Pose` 的 float4 字段顺序。

**原画模式**：以第 4 张图 `Art/Front.jpg` 为正面原画。`Art/Xmas.blend` 是为固定正交机位制作的分层浮雕。原画笔触和光影来自投影纹理。纹理已打包进工程；在 Blender 5.3 中按 F12 查看含透明边缘的最终合成。这个旧版不包含背面或遮挡区域。

`Preview/Comparison.png` 左为原图，右为原尺寸应用图层叠在近似纸色上。`Preview/Wallpapers.png` 展示同一图层在浅色、深色壁纸上的效果。缩放时由 Core Animation 采样。

## 构建与验证

在项目目录运行，应用目标为 macOS 14 或以上，默认按当前 Mac 的架构编译。

```sh
make app     # 使用现有素材，通过 Xcode 工具链构建并本地签名
make run     # 打开摆件
make check   # 校验签名、Metal 多角度及发条灯光、原画像素、透明区域和三档尺寸
make logic-check  # 不依赖 GUI/Blender：逻辑测试、部分布局与 Part ID 一致性
make ambient-check  # 环境效果调度、真实枝面落雪、视觉生命周期与点击区域检查
make paws-check   # 检查摇尾巴和哈欠的 241 个采样点、睡姿闭环和礼盒静止
build/TurnProof --paws  # make check 后，从应用资源渲染关键帧到 build/paws/desktop
make clean   # 只删除 build/ 下的构建产物
build/TurnProof --contacts  # make check 后单独检查骨长、关节连续性及近似碰撞体
build/TurnProof --actions --smooth --rig-demo  # 在 build 中输出 60 fps 的 Action*.png
make daily-desktop  # 登录图形桌面后执行；验证首次发放、重启及减少动态效果，使用 build 内独立进度
```

仓库用 Git LFS 保存 `.blend`、`.mesh`、`.png`、`.mp4` 等素材；首次克隆后运行 `git lfs pull`，否则 `Art/` 中可能只有指针文件。`make logic-check` 可以在没有 Blender 或图形桌面的环境下运行。

首次构建完整版或更新素材时，`make app` 使用已有的 Blender 5.3 运行 `Tools/painted.py`，把 `Art/AssetKit` 的 30 款挂件及其双面彩绘合入 `build/painted` 下的模型副本。金色小鱼和挂绳仍来自原模型。

`make check` 需要 `uv`，Python 依赖版本固定在 `Tools/requirements.txt`。`make model` 通过 Blender 5.3 执行 `Tools/sculpt.py`，**重新生成并覆盖** `Art/Noel.blend`、`Art/Noel.mesh` 和 `Art/CatBind.metal`。`make art` 则重建原画模式的 `Art/Xmas.blend`、渲染图、图标、灯位和音乐。若已手工修改工程，请先另存。自定义 Blender 路径可传 `BLENDER=/path/to/blender`。修改后退出旧应用，再运行 `make run`。
