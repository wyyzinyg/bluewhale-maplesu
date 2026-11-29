# 全新 BluefishSU（v2）方案 —— 目标、边界、架构、里程碑

> 适用设备：Redmi K60 / Android 15 / BL 锁定 / 无持久 root。
> 当前基线：32759（3.22.20-bw），ko 已换新（253952 B，refcount 2），但 `isManager=false`。
> 本文只描述"要建成什么"，不重复历史排障过程。

## 一页结论

1. **不再让"被内核认主"当应用可用性的前提。** 32759 的问题是：身份（isManager）失败 → 整个应用的能力判定失败 → 首页永远"未安装"。全新版把身份与能力解耦：身份有两套（签名认主 / 配置认主），能力有三套后端（KSU / Shizuku / 无），UI 只认"当前哪条通道可用"。
2. **身份走双轨。** A 轨仍是标准签名认主（长期目标，BL 解锁后唯一正道）；B 轨是"配置认主"：由 shell 级写入 `/data/local/tmp/bluewhale/manager.uid`，内核 ko 读它并据此 crown，完全不碰证书长度、签名块、包名解析。B 轨让 K60 这类无持久 root、shell 有写权限的设备立刻可用。
3. **能力走统一后端。** 所有需要提权的动作走一个 `RootBackend` 抽象：`KsuBackend`（sucompat / 自有 ioctl）、`ShizukuBackend`（shell 身份）、`NullBackend`（只读）。UI 不再按"是不是管理器"分支，而按"哪条后端 ready"分支。
4. **应用侧自证。** 诊断页要能在**无 root**条件下证明三件事：自身证书指纹与长度、ko 是否加载（`/proc/modules`）、当前身份来源（A/B/无）。这替代"只能看 dmesg"的盲区。

## 二、目标与边界

### 目标（做到才算完成）

- G1 身份：A 轨修通或 B 轨可用，二者至少一条在 K60 上稳定成立，且重启后由加载器自动恢复。
- G2 能力：应用内执行任意 shell 命令（`id` 返回 `uid=0`）走统一后端，不依赖用户手动选通道。
- G3 可观测：诊断页在无 root 时能给出"身份来源 / ko 状态 / 证书指纹 / 通道 ready"四项，可导出文本。
- G4 交付：每版可构建、可签名、可推送更新、可回滚（现有 CI + CloudBase 链）。

### 边界（明确不做）

- 不解 BL、不用 GhostLock、不在无备用机时 `rmmod` 官方 KSU。
- 不改 Shizuku 私有数据、不手改 `shizuku.json` 充授权。
- 不把"配置认主"当长期安全方案：它只在 `dev` 构建里开，release 构建必须关（编译期宏 `BW_ALLOW_CONFIG_CROWN`）。
- 不重写整套 UI：SukiSU Nova 风格首页保留，只改判定来源。

## 三、架构与模块划分

```
┌ UI 层（Compose）──────────────────────────────┐
│ 首页 RootCard  能力页(无Root/Shizuku)  诊断页  │
└───────────────┬──────────────────────────────┘
                │ 只读 StateFlow<ChannelState>
┌───────────────▼──── 领域层 ───────────────────┐
│ IdentityResolver  →  A(签名) / B(配置) / None │
│ BackendRouter     →  Ksu / Shizuku / Null     │
│ CapabilityProbe   →  只读探测（不触发提权）    │
└───────┬───────────────────────┬──────────────┘
        │                       │
┌───────▼──── 内核侧(ko) ───┐  ┌▼──── 用户态 ──────────┐
│ throne_tracker 认主       │  │ ksud/月虹 加载器       │
│  A: cert v2 + gen 闸门    │  │  B: 写 manager.uid     │
│  B: 读 manager.uid (dev)  │  │  Shizuku: shell 通道   │
│ supercall: GET_IDENTITY   │  │  adb shell: 运维       │
└───────────────────────────┘  └───────────────────────┘
```

模块清单（对应源码位置）：

| 模块 | 位置 | 职责 |
|---|---|---|
| 身份解析 | `manager/.../IdentityResolver.kt`（新） | 汇聚 A/B/None，输出 `Identity(source, uid, gen)` |
| 后端路由 | `.../backend/BackendRouter.kt`（新） | 按 ready 选后端，暴露 `exec(cmd): Result` |
| 只读探测 | `.../probe/CapabilityProbe.kt`（新） | `/proc/modules`、`/dev/dfm*`、Shizuku ping、自身签名 |
| 内核认主 A | `third_party/kernelsu/applied/kernel/manager/apk_sign.c` | cert v2 + gen（已修 32759/32760） |
| 内核认主 B | 同上 + `throne_tracker.c` | 读 `/data/local/tmp/bluewhale/manager.uid`，dev 宏门控 |
| 身份查询 | `include/uapi/supercall.h` + `dispatch.c` | 新增 `GET_IDENTITY` 返回 source/gen/uid |
| 诊断 | `.../ui/diagnostics/*` | 四项自证 + 文本导出 |
| 交付 | `.github/workflows/build-bluewhale-native.yml` + `release/` | 构建/签名/update.json/CloudBase |

## 四、里程碑与验收（只用只读手段）

| 里程碑 | 内容 | 验收（设备侧可做，无需 root） |
|---|---|---|
| M0 观测闭环 | 32760 轨迹文件 + 诊断补"证书指纹" | `cat /data/local/tmp/bw-trace.log` 出现 `search_start`→`candidate`→`cert_size`→`gen` 链；诊断页证书指纹不再是 unavailable |
| M1 身份 B 轨 | ko 读 `manager.uid` 并 crown（dev 宏） | `cat /proc/modules` 有新 ko 大小；`cat /data/local/tmp/bw-trace.log` 出现 `crown_source=config` 且 `crowned uid=10272`；蓝鱼诊断 `isManager=true` |
| M2 应用解耦 | 首页/诊断改从 `IdentityResolver` 取值 | 首页卡显示"已激活（配置认主）"；强停重开、重启后仍一致 |
| M3 统一后端 | `BackendRouter` 接管全部执行入口 | 蓝鱼内执行 `id` 返回 `uid=0`；Shizuku 掉线时自动降级并提示 |
| M4 身份 A 轨收口 | 用 M0 轨迹定位 cert/gen 死点并修 | A 轨下 `crown_source=signature`，B 轨可关 |
| M5 交付与回滚 | 版本化发布、update.json、回滚脚本 | CloudBase 四项 200；旧版可覆盖安装 |

每个里程碑只允许一次刷写 + 一次读结果（用户的规矩）。

## 五、32759 的 `isManager=false` 属于哪一步

- 归属：**M0/M4 的身份 A 轨**（签名认主），不是能力层问题。
- 现状判读：ko 已换新（253952 B），说明载荷更新生效；`isManager=false` 只说明 crown 没发生，可能死在 cert 尺寸/上限/SHA/gen 任一环，**也可能是 crown 匹配包名那步**（`crown_manager` 用 `KSU_PACKAGE_NAME` 在 `/data/system/packages.list` 里找同名条目）。
- 绕过：**B 轨（配置认主）**。内核不再依赖证书，直接读 shell 可写的 uid 文件。A 轨继续用 32760 轨迹定位，但不再阻塞应用可用性。
- 注意 `certificate SHA-256=unavailable` 不是认主线索：当前 APK 只开 v2 签名（`--v3-signing-enabled false`），应用诊断读的是 v3 块，读到 unavailable 属预期；内核只读 v2 块。M0 里把诊断改成读 `PackageManager` 的 signingInfo，才能自证。

## 六、设备侧立刻可做的三件事

1. 装 32760（构建中）→ 月虹跑一轮 → `cat /data/local/tmp/bw-trace.log` 发回。这一份定 A 轨死点。
2. 预置 B 轨输入：`mkdir -p /data/local/tmp/bluewhale && pm list packages -U | grep com.blue.whale.mask` 取 uid，写入 `manager.uid`（内容只要数字）。32761 会读。
3. 固化 Shizuku 拉起命令与 pid 变化记录（`setsid app_process` 的完整命令行 + 端口/包名），供 M3 做"掉线自愈"。

## 七、配置认主（B 轨）契约

### 文件与格式

- 路径：`/data/local/tmp/bluewhale/manager.uid`
- 内容：UTF-8，**单行十进制 uid**，4–6 位数字，行尾允许一个 `\n`；不允许空格、注释、包名、`0x` 前缀、负号。示例：`10272`
- 权限：目录 `/data/local/tmp/bluewhale` 0755；文件 0644，属主 shell:shell 或 root:root
- 写入方式：写 `manager.uid.tmp` 后 `mv` 覆盖（原子替换，避免内核读到半行）

### 内核侧硬性拒绝条件（任一命中即不 crown）

| 代号 | 条件 |
|---|---|
| 1 | 打不开文件（ENOENT / EACCES 等，errno 记入日志） |
| 2 | 不是普通文件（目录、FIFO、符号链接） |
| 3 | 文件大小 > 16 字节 |
| 4 | 内容含非数字字符（空白、负号、`0x`、多行） |
| 5 | uid == 0 |
| 6 | 文件 mode 有 world-write 位（002） |
| 7 | `/data/system/packages.list` 中**没有** `KSU_PACKAGE_NAME`（未安装/已被移除） |

### 判定顺序

1. dev 构建（`BW_ALLOW_CONFIG_CROWN`）先判 B 轨；B 轨 reject 后**回落 A 轨**，两条路的 trace 都记。
2. release 构建整段编译掉，行为与 A 轨一致。

### trace 字段（`/data/local/tmp/bw-trace.log`，格式 `[tag] path a=<int> b=<int>`）

| tag | a | b |
|---|---|---|
| `config_open` | `-errno` | 0 |
| `config_parse` | 解析出的 uid | 原始字节长度 |
| `config_reject` | 拒绝代号 1–7 | 原始内容（超长截断为前 8 字节） |
| `config_uid_mismatch` | 文件里的 uid | 0 |
| `config_crown` | 生效 uid | 当时 gen |
| `search_start` / `candidate` | 0 | 0 |
| `cert_size` | 实际证书长度 | 期望长度 |
| `cert_overlimit` | 实际证书长度 | `CERT_MAX_LENGTH` |
| `cert_sha` | 1=匹配 / 0=不匹配 | 0 |
| `candidate_gen` | `ksu_manager_apk_gen` 返回值 | `KSU_MANAGER_MIN_GEN` |
| `crowned` | crown 后 `ksu_manager_appid` | 0 |

### 代号 7 与 `config_uid_mismatch` 的边界（脚本按这个判）

| 现象 | trace 记录 | 含义 |
|---|---|---|
| 文件 uid 指向的包不在 `packages.list` | `config_reject a=7` | 本包没装好/被移除，与 uid 无关 |
| 本包在表里，但文件 uid ≠ 本包 uid | `config_uid_mismatch a=<文件uid> b=<本包uid>` | **文件没同步**（旧 uid 残留、克隆/多用户） |
| 文件 uid == 本包 uid | `config_crown a=<uid> b=<本包uid>` | 命中，直接 crown |

所以 K60 这台机器重装后的旧值残留（10332 → 10272）走的是 **`config_uid_mismatch`**，不是代号 7；看到代号 7 只说明本包不在 `packages.list`。
两端都会继续回落 A 轨，A 轨 trace 紧随其后，可据此区分"文件没同步"与"内核拒绝"。

判读规则：trace 里**有 `config_*` 且最后出现 `config_crown`** → B 轨生效；**完全没有 `config_*`** → 这份 ko 不含 B 轨（32759 即如此；32760 起才有 trace）；**只有 `config_reject`** → 按代号查上表。

### uid 变更策略

- 内核**不缓存**配置结果：每次 late-load 的 `throne_tracker` 都重读文件，文件是唯一权威。
- 应用自身（如 uid 10272）**无法写** `/data/local/tmp`（归 shell:shell），只能读。发现 `文件 uid ≠ 自身 uid` 时，诊断页显示：`配置认主 uid 不一致：文件 10332 / 实际 10272`，并给出一行让 shell 重写的命令。
- 重装、克隆、多用户导致 uid 变化 → 由设备侧脚本在**安装后**重写，流程固定为：写 → `cat` 校验内容 → `stat -c %a` 校验 0644 且不带 world-write → 与 `pm list packages -U` 的 uid 对比。
- 旧文件不删，直接原子覆盖；内核遇到空文件/半行按代号 4 拒绝，不会误 crown。

## 八、构建与获取渠道（正式，唯一口径）

- 分支：`feat/32739-bluefishsu`
- 工作流：`.github/workflows/build-bluewhale-native.yml`（`workflow_dispatch`，`inputs.target=32739`）
- 变体：`inputs.variant` ∈ {`release`（默认）, `dev`}
  - `dev` 定义：编译追加 `-DBW_ALLOW_CONFIG_CROWN=1`，`versionName` 后缀 `-dev`，APK 名 `bluewhale-manager-v<ver>-dev.apk`，只发 `dev/` 子路径，**不进正式 `update.json`**
- 回执校验：CI 的 `out/build-receipt.json` 需含 `identity`、六 KMI `OK`；版本白名单门禁当前固定 failure（expected 只认 32737/32738/32739），属已知，产物照出
- 发布：CloudBase `serviceName=bluewhale-release`；正式 `update.json`，dev `dev/update.json`
- 交付：APK 文件本体，不给裸链接
- 现状：dev 渠道已落地（2026-11-29）。`inputs.variant=dev` 时 CI 注入 `BW_ALLOW_CONFIG_CROWN=1`，版本名带 `-dev`，APK 名带 `-dev`；release 变体该宏为 0，B 轨整段不编译。
- 查询方式（只认这两条）：`GET /repos/wyyzinyg/bluewhale-maplesu/actions/runs?branch=feat/32739-bluefishsu` 取最新 `build-bluewhale-native` 的 run id；或按版本名 `3.22.22-bw-dev` 查 CloudBase `dev/update.json`。
