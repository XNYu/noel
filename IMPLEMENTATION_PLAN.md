# Noël · 上发条，和吵不醒的猫

**范围更新**：选 B「慵懒傲娇型」。本轮先做猫咪动作、四种花色、挂件点击与整体拖动惯性；音乐播放与节拍联动暂缓。当前用网格 v2 顶点中的部件编号代替独立 JSON，保留单批绘制。下文为原始提案及依赖分析，实际进度以 `Noel.html` 手动看板为准。

> **实现状态说明**：本文保留为最初的设计提案与任务拆解。当前可运行范围、礼物数据的实际位置（`~/Library/Application Support/Noël/`）、构建方式和验收命令以根目录 `README.md` 为准；文中的 12 天季历、隐藏摆件、声音/节拍等条目是否落地，也以 README 和 `Noel.html` 看板为准。

讨论稿 · 2026-12-14 · 日期是目标窗口，不是已经承诺的发布日。下文标为“建议”的交互数值先用原生样机验证。

## 0. 范围

**不碰它时，它安静地睡；碰它时，它回应你，然后继续睡。** 默认静音、桌面层、不开机表演、不主动索取权限。悬停只触发小动作；开声音也不等于允许悬停播放声音。所有大动作都来自主动操作。日期彩蛋默认是静态或局部变化，不全屏飘雪。

- V1 必保：办公室约束、呼吸与慢灯、上发条到余音消失、摸猫、保留现有流畅旋转。目标增强：耳尾偶动、点挂件、移动惯性。翻身和甩雪可单独延期。
- V2 必保：可补领的礼物、圣诞寄语。增强：四种猫色、平安夜和圣诞彩蛋。番茄钟后置。
- 不重画整套二维图层，不换 Rive，不改成八视角序列，不做账户、云同步或自动发送。原画模式保留基本功能，不承诺和三维版逐项等价。

## 1. 现状与风险

- 原生 AppKit + Metal 已有完整旋转模型。Blender 按对象建模，但 `Tools/forms.py` 将对象合并为顶点、材质、细节值和索引；运行时没有每个球的身份、挂点及可见性。不能只按材质摆动，否则钥匙、铃铛、铜边可能一起动。
- `TreeView` 按位置判断旋转/移动，`Turntable` 估算钥匙命中、管理显示刷新和短弧回正。保留树冠拖转、底座移动、Option 拖动、双击回正、右键菜单和减少动态效果。不能让点猫触发回正或让拖动触发音符。
- `DesktopTree` 当前默认置顶、启动摆动，重开会浮到前台。`AVAudioPlayer` 播放 `Tools/music.py` 预合成的整段 WAV。现有灯光只改变亮度，不跟随音符。遮挡、电池、透明穿透需要实机验收。
- 当前包为 arm64、macOS 14+、ad hoc 本机签名。能在开发机运行不等于能在公司受管 Mac 上安装。桌面层也不保证共享整个桌面时隐身，另提供“隐藏摆件”。

## 2. 先试的 30 秒

1. **静置**：胸腹以接触面为锚，四秒一呼吸，峰谷高度差约 2%，头、爪和底座不漂。灯泡错相，建议 6–9 秒一轮，低对比暖光；耳或尾每 20–60 秒随机轻动一次，不同时抢戏。
2. **靠近**：耳朵轻偏向光标；在猫上停留约 0.5 秒，微微咕噜、睁一只眼又闭上。悬停无声且移出后才重置。短时连点先甩尾，最多翻一次身，不无限叠动作。
3. **上弦**：底座右边的钥匙是侧视的，硬要求用户绕一条窄轴画圆很难。建议按住后以按下时的钥匙中心为固定圆心，按屏幕平面绕圈，捕获到松手；模型仍绕真实轴旋转。隐藏引导，只在首次按住时显示一小段弧线。保留点一下上一个乐句作为无障碍捷径。
4. **松手**：建议一圈一个完整短句，最多三圈；每整圈机械回弹一次，开声才“咔哒”。反向空转，不扣能量；小于四分之一圈回弹，其余不足一圈的有效上弦松手补足到乐句边界，不伪造整圈音。播放中再上弦暂停计量，松手从下一音续奏，不重播开头。菜单随时停止。
5. **听它走完**：首曲《平安夜》自编八音盒段落。钥匙倒转、灯按音符亮、铃铛和尾巴轻摆。最后四个起音间隔建议乘 1、1.2、1.55、2.1，音高、琴齿余响不变，最后一颗灯跟余音熄回待机亮度。默认树不自转，菜单保留“演奏时转树”，避免发条转去背面。第二首《O Tannenbaum》不阻塞首发。

## 3. 接口与数据归属

- T01 固定 `PartID / Gesture / Pose / NoteEvent / OfficePolicy`，测试注入单调时钟、随机种子和当地日历。输入只产生意图；发条、猫、挂件分别计算，不把所有组合塞入一个状态机。猫的覆盖顺序：受惊 > 被摸 > 听歌 > 睡眠。动作结束回当前环境；减少动态效果优先。
- T03 持有导出格式：保留 v1 基础网格，附带版本化 `Noel.parts.json`，记录网格校验值、顶点范围、稳定 ID、父部件、局部轴心、轴、权重和挂点。T08 载入时核对版本和边界，错配禁用部件互动，不误点。姿势在阴影和颜色通道共用。命中取当前可见的最前部件，不按正面矩形猜；透明处、钥匙孔和光晕不接管点击。只读局部采样或低成本代理，不把整帧同步拷回 CPU。
- T04 持有 `SpringState` 和按拍编排的 `Score`。同一个单调时间轴输出起音时间、音高、力度、节拍、剩余弦量。T09 将相对起音映射到音频样本时钟；T10 消费同一批事件，不按渲染帧计时。静音也有节拍，开声从当前拍之后加入，不补播。休眠、切换模式、音频失败均可取消队列，旧回调按播放代号失效。
- T06 持有 `UserDefaults` 的 `officeVersion/soundEnabled/hidden/rotateDuringMusic`；保留 `origin/height/illustration/twinkle`。首次进入办公室版建议将旧默认置顶和主动置顶统一重置为桌面层一次，之后尊重选择；若不再允许置顶则移除入口。铜扣与菜单共用一个开关。隐藏、退出、系统睡眠停止声音和大动作，唤醒不补播；遮挡只停绘制，不延长已主动开始的音乐。
- T07 持有本地 `season-v1.json`：年份、已拆日期集合、猫色；装饰位置由日期和固定表推导。采用本地日期，12/14–12/25 含首尾 12 格，跨日/回拨不重复。建议当天可亲拆一件，迟到的旧格可选一次补挂，25 日最后一格必须亲拆。T12 持有单人 `card-v1.json`：年份、昵称、短留言，独立导入，不改签名包，不附名单、不联网。留言是本地明文，按日揭晓是仪式，不是保密机制。未知版本保留原文件并提示，不静默覆盖。

## 4. 测试策略

- 基线 `make check`：原画、三档尺寸、模型多角度、发条与灯、签名。它依赖 macOS/Metal，不能证明声音、透明穿透、实际帧率或受管设备安装成功。
- `make logic-check`（已提供）：纯 Swift 逻辑检查、`ScenePose`/`Pose` 布局检查和 Part ID 一致性检查，不需要联网、真实同事资料或系统权限；需要依赖 GUI/Blender 的检查仍留在 `make check` 与各证明脚本里。
- 平台验收另跑：浅深壁纸、底下放一个可点窗口、60/120 Hz、接电/电池、先开灯再拖动及双击、遮挡恢复、音频设备不可用。记录呈现时间和空闲资源，不用 CI 墙钟阈值代替手感测试。

## 5. 目标排期

- **12/14–15**：先确认分发可行性、穿透、可动部件和节拍表。先试一个钥匙、一段旋律、一只会呼吸的猫；不等所有装饰完成。
- **12/16–17**：原生闭环，试短拧、满拧、松手、补弦、静音，验证最后四音。并行补摸猫、挂件和移动反馈。
- **12/18 周五**：V1 小范围试用目标。未过静音、可运行、穿透、回正门槛就不发原生包。网页兜底在 15 日做决定，不等到周五。
- **12/21–23**：V2，礼物进度与寄语优先，换猫色和日期彩蛋随后；23 日冻结并模拟跨日。**12/24–25** 只验收日期表现与修复，不把首测留到当天。
- 波次是依赖层级，不是天数。日历规则可早写，分发支线可独立走；同一人串行开发时按必保范围排，超出容量按第 10 节裁剪。

## 6. 依赖图

```mermaid
flowchart TD
  T01["T01 接口与测试"]
  T02["T02 分发试验"]
  T03["T03 部件与挂点"]
  T04["T04 发条与乐谱"]
  T05["T05 猫和待机"]
  T06["T06 办公室策略"]
  T07["T07 日历规则"]
  T08["T08 变形与拾取"]
  T09["T09 原生声音"]
  T10["T10 原生首版"]
  T11["T11 挂件与惯性"]
  T12["T12 本地寄语"]
  T13["T13 V1 验收"]
  T14["T14 节日美术"]
  T15["T15 V2 集成"]
  T16["T16 网页兜底"]
  T17["T17 可选专注"]
  T01 --> T03
  T01 --> T04
  T01 --> T05
  T01 --> T06
  T01 --> T07
  T03 --> T08
  T04 --> T09
  T08 --> T10
  T09 --> T10
  T05 --> T10
  T06 --> T10
  T03 --> T11
  T07 --> T12
  T10 --> T13
  T11 --> T13
  T02 --> T13
  T08 --> T14
  T07 --> T14
  T13 --> T15
  T14 --> T15
  T12 --> T15
  T02 --> T16
  T04 --> T16
  T15 --> T17
```

## 7. 任务清单

### T01 交互接口和测试入口 · 负责人：核心逻辑
**Wave**: W0
**Dependencies**: None
**Write scope**: `Sources/InteractionTypes.swift`, `Tests/Runner.swift`, `Tests/Fixtures.swift`, `Makefile`
**Deliverables**: 固定第 3 节事件与姿势类型、时钟和取消标识。定义点按/拖转/移动/上弦互斥规则和独立测试入口。
**Automated tests**: 重放输入序列，覆盖移动阈值、离窗松手、取消、重复事件、假时钟跳跃。
**Acceptance**: 每个按下序列只有一个动作所有者；不改当前渲染结果。

### T02 公司环境试验 · 负责人：分发
**Wave**: W0
**Dependencies**: None
**Write scope**: `Tools/check-package.sh`, `Docs/Distribution.md`
**Deliverables**: 检查架构、签名和受管设备分发要求；确认允许的 Developer ID 签名、公证或组织渠道。无渠道则激活 T16，不指导绕过策略。
**Automated tests**: 对本地包、缺失资源和无分发签名的样本分类，区分“本地可用”和“可分发”。
**Acceptance**: 15 日前有明确路径或切换决定。没有授权设备实测就标“未验证”，不假定同事能打开。

### T03 动画部件导出 · 负责人：Blender
**Wave**: W1
**Dependencies**: T01
**Write scope**: `Tools/forms.py`, `Tools/kitten.py`, `Tools/foliage.py`, `Tools/sculpt.py`, `Tools/check_parts.py`, `Art/Noel.blend`, `Art/Noel.mesh`, `Art/Noel.parts.json`
**Deliverables**: 分类身体、头、爪、左右耳和耳绒、三段以上尾骨、三态眼皮，树层、钥匙、铜扣、礼盒、每只球铃及灯。为挂钩设真实轴心。
**Automated tests**: 两次导出 ID 稳定；检查范围、父子循环、尾权重、挂点和缺件；静态零姿势对照。
**Acceptance**: 转到背面仍识别独立挂件；单独转耳不撕裂耳绒，猫爪固定。

### T04 上弦与音符时间轴 · 负责人：音乐逻辑
**Wave**: W1
**Dependencies**: T01
**Write scope**: `Sources/Winding.swift`, `Sources/Score.swift`, `Tests/WindingTests.swift`
**Deliverables**: 按第 2 节建议实现角度解包、中心死区、棘轮、限幅、补弦、倒转和《平安夜》短句；第二曲作为独立乐谱。
**Automated tests**: 跨正负 π、来回抖动、逆转、三圈封顶、残余弦量、停止重启；末音间隔递增，音高序列不变。
**Acceptance**: 同样动作在不同刷新率上圈数、咔哒次数和尾奏一致；没有截断半个乐句。

### T05 吵不醒的猫 · 负责人：角色动作
**Wave**: W1
**Dependencies**: T01
**Write scope**: `Sources/CatMotion.swift`, `Sources/IdleLights.swift`, `Tests/CatTests.swift`
**Deliverables**: 呼吸、错相灯、耳朵跟随和随机耳尾；悬停咕噜和单眼偷看、连点甩尾翻身、受惊瞪眼回睡、听歌摆尾。悬停不产生声音事件。
**Automated tests**: 固定种子模拟一小时，核对周期、幅度、事件间隔和冷却；覆盖动作打断、光标离开、减少动态效果。
**Acceptance**: 一直悬停不会循环偷看，连点也不进入持续清醒；四种猫色复用同一动作。

### T06 安静模式 · 负责人：平台
**Wave**: W1
**Dependencies**: T01
**Write scope**: `Sources/OfficePolicy.swift`, `Sources/PowerObserver.swift`, `Tests/OfficeTests.swift`
**Deliverables**: 首次迁移、桌面层、静音、隐藏、遮挡和电源事件；建议可见待机 12 帧、用电池 6 帧或静态、完全遮挡暂停；交互期间保持显示同步。
**Automated tests**: 模拟旧偏好、二次启动、遮挡/恢复、睡眠、低电量、减少动态效果；不靠真实电池。
**Acceptance**: 无主动操作时无音频输出、无大幅转动，恢复时不补播积压事件。

### T07 十二格礼物规则 · 负责人：日历
**Wave**: W1
**Dependencies**: T01
**Write scope**: `Sources/Advent.swift`, `Sources/SeasonStore.swift`, `Tests/AdventTests.swift`
**Deliverables**: 注入当地日历，计算可开、已开、补挂和节日状态。原子保存第 3 节进度，写失败不假装成功。
**Automated tests**: 12/13、14、18、24 17:59/18:00、25、26、跨年、回拨、重启和损坏文件；补挂不提前开最后一格。
**Acceptance**: 18 日初次打开有四个往日格和一个今日格；25 日才可揭晓寄语，过节后可回看当季已拆内容。

### T08 批量变形和可见部件命中 · 负责人：Metal
**Wave**: W2
**Dependencies**: T03
**Write scope**: `Sources/ToonRenderer.swift`, `Sources/Model.metal`, `Sources/PartMap.swift`, `Tools/TurnProof.swift`, `Tools/verify_parts.py`
**Deliverables**: 同批次顶点按 ID 取姿势；颜色、阴影、拾取共用变形。先验证透明面板实际点击穿透，必要时基于局部覆盖更新窗口忽略鼠标状态，捕获拖动期间不切换。
**Automated tests**: 比对不同角度、尺寸的 ID、透明角、钥匙孔、隐藏挂件和光晕；格式错配退回静态；不引入逐帧同步读回。
**Acceptance**: 图形和点击目标对齐。真实下层窗口可在透明处收到首次单击；若平台方案不可靠，不能用仅返回空视图冒充穿透。

### T09 原生八音盒 · 负责人：音频
**Wave**: W2
**Dependencies**: T04
**Write scope**: `Sources/MusicEngine.swift`, `Sources/Tine.swift`, `Tests/MusicTests.swift`
**Deliverables**: 用系统 AVAudioEngine/AVAudioPlayerNode 调度单音 PCM，复用现有短起音、正弦泛音和衰减思路。棘轮、五声音阶、咕噜均经过总静音；不申请麦克风权限。
**Automated tests**: 离线采样检查频率、渐慢的起音位置、尾音释放和限幅；模拟无设备、中断、过期队列和静音切换。
**Acceptance**: 渐慢不降调，静音不启动输出，设备失败仍能无声上弦，无系统提示音泄漏。

### T10 原生可玩首版 · 负责人：Mac 集成
**Wave**: W3
**Dependencies**: T08, T09, T05, T06
**Write scope**: `Sources/DesktopTree.swift`, `Sources/TreeView.swift`, `Sources/Turntable.swift`, `Sources/GestureRouter.swift`, `Tests/GestureTests.swift`, `Makefile`
**Deliverables**: 接好办公室策略、按压捕获、发条、声音、铜扣、摸猫、灯光、铃尾节拍、隐藏/找回和菜单。删除常规启动与找回时的强制置顶和摆动。先验证一乐句。
**Automated tests**: 回放“静音上弦 → 开声 → 再上弦 → 停止”、拖出窗口、钥匙在背面、摸猫与回正冲突、切换原画及取消。
**Acceptance**: 不看说明能通过钥匙完成一次体验；回正、移动和停止可靠，静音下全部反馈仍可见。

### T11 装饰与移动物理 · 负责人：动效
**Wave**: W2
**Dependencies**: T03
**Write scope**: `Sources/OrnamentMotion.swift`, `Sources/DragMotion.swift`, `Tests/MotionTests.swift`
**Deliverables**: 挂点阻尼摆动和五声音阶映射；拖动时树层滞后，甩动超过阈值可生成局部雪及受惊事件，带冷却。提供禁用甩雪的开关。
**Automated tests**: 不同采样率模拟轻拖、急甩和连点；约束角度、回稳、雪粒数量、冷却和音符集合。
**Acceptance**: 挂钩固定、各球独立；正常挪位置不触发惊醒或音效。

### T12 一人一句话 · 负责人：个性化
**Wave**: W2
**Dependencies**: T07
**Write scope**: `Tools/make_card.py`, `Sources/CardReader.swift`, `Tests/CardTests.swift`, `Fixtures/ExampleCard.json`
**Deliverables**: 离线生成单人配置，读取并校验年份、长度和纯文本。无配置使用公共祝福；示例仅用虚构数据。
**Automated tests**: 两名虚构收件人相互隔离；空白、日文、emoji、错误版本、缺失配置和未到日期。
**Acceptance**: 每份只含本人寄语，主程序不变，不把真实寄语放进仓库或日志。

### T13 V1 联调与发放判断 · 负责人：发布
**Wave**: W4
**Dependencies**: T10, T11, T02
**Write scope**: `Sources/TreeView.swift`, `Sources/Turntable.swift`, `Sources/DesktopTree.swift`, `Sources/Model.metal`, `Tools/verify.py`, `Tools/FramePacing.swift`, `README.md`
**Deliverables**: 接入点挂件、移动晃动与可选甩雪，保留菜单和回正；记录受管机试用结论与可发范围。
**Automated tests**: 既有检查、交互回放、变形不裁切；独立采集两屏开灯拖动及回正间隔，不将硬件帧率写成普通单测。
**Acceptance**: 通过静音、首次点击穿透、双击回正、遮挡、无权限启动和分发检查才发原生版；否则仅本地预览或经确认的网页版。

### T14 节日部件与猫色 · 负责人：美术
**Wave**: W3
**Dependencies**: T08, T07
**Write scope**: `Tools/festive.py`, `Art/Festive.mesh`, `Art/Festive.parts.json`, `Sources/FestivePalette.swift`, `Tests/FestiveTests.swift`
**Deliverables**: 使用独立附加资产，不覆盖 V1 模型。袜子、拐杖糖、鱼等按固定挂点排布，最后礼物含卡片；橘、三花、黑、奶牛四套毛色，帽子、星光、局部雪。
**Automated tests**: 各日期槽位、遮挡冲突、配色区域、帽子跟随头部，缺资产回退到普通橘猫。
**Acceptance**: 四色都看清眼睛和微笑；凑齐装饰仍能摸猫、点铜扣、上发条。

### T15 V2 礼物集成 · 负责人：节日发布
**Wave**: W5
**Dependencies**: T13, T14, T12
**Write scope**: `Sources/DesktopTree.swift`, `Sources/TreeView.swift`, `Sources/Turntable.swift`, `Sources/ToonRenderer.swift`, `Sources/Model.metal`, `Makefile`, `Tools/verify.py`, `README.md`
**Deliverables**: 礼盒交互、补领、拆礼物自动挂饰、菜单换色和导入卡片。当地 24 日 18:00 星光和克制的雪、25 日睡帽和亲拆寄语，日期变动不主动弹窗或出声。
**Automated tests**: 假日历全流程、重复点击、旧版升级、读写失败、换色重启、减少动态效果、日历与音乐并发。
**Acceptance**: 23 日前演练 24/25 日，验证个人包没有混入他人数据；礼物失败不影响 V1。

### T16 条件支线：可离线打开的网页 · 负责人：Web
**Wave**: W2
**Dependencies**: T02, T04
**Write scope**: `Web/index.html`, `Web/scene.js`, `Web/music.js`, `Web/assets/*.png`, `Web/check.mjs`
**Deliverables**: 仅受管机原生分发不通或确认需要跨平台时做。使用本地透明原画和少量分层，Canvas + Web Audio 实现发条、音符、摸猫、点挂件。无外部请求，不承诺桌面层、跨应用穿透或全角度模型。
**Automated tests**: 共用 T04 乐谱样例对齐起音、点按区域、未交互无声、后台停绘、离线无请求；另测目标浏览器实际允许的打开方式。
**Acceptance**: 无安装即可在允许的浏览器里走完一次互动。不能打开本地网页则单列渠道问题，不自动部署或上传素材。

### T17 可选：专注模式 · 负责人：计时
**Wave**: W6
**Dependencies**: T15
**Write scope**: `Sources/FocusTimer.swift`, `Sources/DesktopTree.swift`, `Sources/TreeView.swift`, `Sources/Turntable.swift`, `Tests/FocusTests.swift`
**Deliverables**: 单独显式进入，不复用普通模式三圈上限；一圈五分钟，五圈 25 分钟。到时伸懒腰，仅获准出声时播短句。
**Automated tests**: 假时钟验证五圈、取消、睡眠恢复、过期只提醒一次、静音和退出模式。
**Acceptance**: 不开专注时上弦含义完全不变；不阻塞圣诞版本。

## 8. 文件与交接

同一波每项只有标题中的主责角色写入指定路径。公共接口由 T01 维护；Makefile 依次 T01、T10、T15；Metal 依次 T08、T13、T15；桌面入口依次 T10、T13、T15、T17。T14 只做附加资产。跨任务改接口先更新契约与样例。交接报告列出改动路径、契约、测试结果、未做的实机项及原因、新依赖/权限/数据格式。无需新服务或第三方运行库。

## 9. 各波验收

- W0 核心逻辑：固定输入样例，分发负责人给出两条路径；`make logic-check` 可运行。
- W1 核心逻辑：逻辑测试通过，模型与部件校验一致，临时日历可重放。
- W2 Metal：`make check`、局部命中、音符和物理样例通过。若激活 T16，网页另验，不阻塞原生联调。
- W3 Mac 集成：用样机完成 30 秒闭环；节日资产独立验收，不作为 V1 前置。
- W4 发布：T13 办公室与性能清单，记录实际可分发渠道。
- W5 节日发布：跨日演练和两份虚构寄语隔离测试通过。
- W6 计时：仅选择开发时验收计时与普通模式隔离。

## 10. 关键路径与待拍板

最短原生路径是 T01 → T03 → T08 → T10，与 T01 → T04 → T09 → T10 并行，T13 决定是否能交给同事。先保最后几音、安静待机和不挡工作；优先砍番茄钟、第二首、整身翻滚、甩雪和多种装饰造型，不砍静音和可停止。若网页成为唯一渠道，先交付发条与猫，另评估 Web 礼物版，不承诺双端同时全量上线。

建议先拍板三件事：每圈换一个乐句而非固定秒数；演奏默认不转树；迟到的礼物允许补挂。首次试用只问两句：“你知道怎样让它唱起来吗？”“它停下时，你还想再拧一下吗？”
