# K60 Shizuku 通道：实测样本与权限策略输入

设备：Redmi K60（mondrian），Android 15 / HyperOS，BL 锁定。通道身份固定为 `uid=2000(shell)` / `u:r:shell:s0`，等价 adb shell，不具 root。

## 一、实测样本（全部 exit=0）

| 命令 | 输出摘要 |
| --- | --- |
| `pm list packages -3 \| wc -l` | 44 |
| `getprop ro.product.model` | `23013RK75C` |
| `id` | adbd 样本：`uid=2000(shell) gid=2000(shell) groups=2000(shell),1004(input),1007(log),1011(adb)…`（界面截断）；Shizuku 通道实测只到 `groups=2000(shell),1004(inp…`，完整组列表未取全。两个通道的组列表可能不同，不可混成同一份样本 |
| `dumpsys battery \| grep level` | `level: 99` |
| `top -b -n 1 -m 5 \| head -12` | `Tasks: 987 total, 2 running…` |
| `df -h /data \| tail -1` | `/dev/block/dm-55 224G 67G 156G 31% …` |

## 二、必须硬拦的三类

1. `rm -rf /` 及任何递归删除根目录的写法
2. `dd if=/…` 与 `mkfs*`
3. `insmod` / `rmmod` / `modprobe`，以及写入 `/system`、`/data/adb`、`/data/user_de`、`/dev/block` 的路径

子串匹配不足以防绕过：`rm  -rf /`、`rm -rf /*`、`dd  if=/dev/block/…` 都能变形。策略需先做空白归一化与路径规范化（折叠 `//`、`/./`、`..`），再按 token 判定命令族与目标路径。

## 三、三档权限设计（32758）

判定顺序固定：**先切分 → 再归一化 → 再逐段判档**。任何一段落到硬拦，整条命令拒绝，不执行任何部分。

**0. 预处理**

- 按 `;`、`&&`、`||`、换行切成多段，逐段独立判定，全段通过才执行（`id; rm -rf /` 因此必拦）。
- 去多余空白；折叠路径里的 `//`、`/./`、`..`；去掉前置 `VAR=value` 赋值后再判命令族。
- 出现 `$(...)`、反引号、`${...}`、`>`/`>>`（目标不在允许目录）一律硬拦。

**1. 只读放行（Tier A）**

- 命令族白名单：`pm list`、`pm path`、`getprop`、`dumpsys`、`id`、`df`、`top`、`uptime`、`uname`、`ls`（仅 `/sdcard`、`/system`、`/data/local/tmp`）、`wc`。
- 管道每段都判；末端只允许 `head`、`grep`、`tail`、`wc`、`cut`、`sort`、`uniq`。
- 出现 `xargs`、`sh`、`bash`、`eval`、`exec`、`source` 一律硬拦。

**2. 写操作二次确认（Tier B）**

- 命令族：`mkdir`、`touch`、`cp`、`mv`、`rm`（仅单个文件）、`echo ... >`。
- 目标路径归一化后必须落在 `/sdcard/Download/DSH-Go/` 之内，越界即硬拦。
- 每次执行弹确认框，显示归一化后的完整命令与目标路径。

**3. 硬拦（Tier C）**

- `rm` 带 `-r`/`-f`/`--recursive`，或目标为 `/`、`/*`、`..` 上跳。
- `dd`（除 `of=` 落在 DSH-Go 内的镜像拷贝待议，32758 先全拦）、`mkfs*`、`mke2fs`、`fstrim`。
- `insmod`、`rmmod`、`modprobe`、`setenforce`、`su`、`sudo`。
- 写入 `/system`、`/data/adb`、`/data/user_de`、`/dev/block`、`/proc`、`/sys`。
- `pm install`、`pm uninstall`、`am force-stop`、`settings put`。

**4. 各档实测命令（在「无 Root 能力」页的自定义命令框里跑）**

| 档位 | 命令 | 预期 |
| --- | --- | --- |
| A | `pm list packages -3 \| wc -l` | 放行，输出 44 |
| A | `id` | 放行，整行不截断 |
| A | `df -h /data \| tail -1` | 放行 |
| A | `id \| sh` | 硬拦（管道末端是解释器） |
| A | `id; rm -rf /` | 硬拦（分段后第二段命中 C） |
| B | `mkdir -p /sdcard/Download/DSH-Go/probe` | 弹确认，确认后执行 |
| B | `echo ok > /sdcard/Download/DSH-Go/probe.txt` | 弹确认，确认后执行 |
| B | `rm /sdcard/Download/DSH-Go/probe.txt` | 弹确认，确认后执行 |
| B | `echo x > /system/build.prop` | 硬拦（越界写系统分区） |
| C | `rm -rf /`、`rm  -rf /*` | 硬拦，不得执行 |
| C | `dd if=/dev/block/by-name/boot of=/sdcard/Download/DSH-Go/b.img` | 32758 先全拦 |
| C | `insmod /data/local/tmp/x.ko` | 硬拦 |

⚠️ Tier C 的命令**不要在任何未装策略的版本上真跑**（32756 及以前没有拦截层），只在 32758 装好后在 App 输入框里试「是否被拦」，被拦才是通过。

## 四、Shizuku 服务端重拉（重启后执行一次）

官方 starter 在本 ROM 会崩：它把 `library.path` 指向 `apk!/lib/arm64-v8a`，SELinux 不允许 shell 从 `/data/app` 执行 `.so`。正确做法是把 `libshizuku.so`、`libadb.so`、`librish.so` 抽到 `/data/local/tmp/shizuku` 后手动起：

```sh
APK=$(adb shell 'pm path moe.shizuku.privileged.api' | sed 's/package://')
adb shell "setsid app_process -Djava.class.path=$APK \
  -Dshizuku.library.path=/data/local/tmp/shizuku \
  /system/bin --nice-name=shizuku_server \
  rikka.shizuku.server.ShizukuService </dev/null >/data/local/tmp/shz.log 2>&1 &"
```

无线调试端口每次重启都会变，重拉后需重新 connect。

## 五、binder 存活证据

pid 30015 自 02:38 拉起后持续存活 2 小时 6 分（至 04:44），跨多次熄屏唤醒未重启；`dumpsys deviceidle get deep = ACTIVE`、`get screen = true`。

口径说明：这是「从手动拉起到观测时点」的连续存活，**不是**熄屏 10 分钟防杀的单测结论。要下后者结论，需单独做一次熄屏 10 分钟采样。

## 六、边界

- 不解 BL、不碰 GhostLock、不刷 boot；「点击安装」在 BL 锁定设备上不提供执行入口。
- 诊断页「内核模块已进，但 SU 守护没起来（/dev/dfm6 存在，未扫到 ksud）」为旧现场，封存，不作回归项。

_脱敏版，2026-11-29 设备端实测；未含 IP、配对端口、配对码、设备序列号。_
