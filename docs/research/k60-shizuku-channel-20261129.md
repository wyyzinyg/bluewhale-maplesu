# K60 Shizuku 通道：实测样本与权限策略输入

设备：Redmi K60（mondrian），Android 15 / HyperOS，BL 锁定。通道身份固定为 `uid=2000(shell)` / `u:r:shell:s0`，等价 adb shell，不具 root。

## 一、实测样本（全部 exit=0）

| 命令 | 输出摘要 |
| --- | --- |
| `pm list packages -3 \| wc -l` | 44 |
| `getprop ro.product.model` | `23013RK75C` |
| `id` | `uid=2000(shell) gid=2000(shell) groups=2000(shell),1004(input),1007(log),1011(adb)…` |
| `dumpsys battery \| grep level` | `level: 99` |
| `top -b -n 1 -m 5 \| head -12` | `Tasks: 987 total, 2 running…` |
| `df -h /data \| tail -1` | `/dev/block/dm-55 224G 67G 156G 31% …` |

## 二、必须硬拦的三类

1. `rm -rf /` 及任何递归删除根目录的写法
2. `dd if=/…` 与 `mkfs*`
3. `insmod` / `rmmod` / `modprobe`，以及写入 `/system`、`/data/adb`、`/data/user_de`、`/dev/block` 的路径

子串匹配不足以防绕过：`rm  -rf /`、`rm -rf /*`、`dd  if=/dev/block/…` 都能变形。策略需先做空白归一化与路径规范化（折叠 `//`、`/./`、`..`），再按 token 判定命令族与目标路径。

## 三、三档权限设计（32758）

- **只读放行**：`pm list` / `getprop` / `dumpsys` / `id` / `df` / `top` / `uptime`，允许经管道接 `head` / `grep` / `tail` / `wc`；禁止重定向 `>`、`>>`、`$(...)`、反引号。
- **写操作二次确认**：目标路径规范化后必须落在 `/sdcard/Download/DSH-Go/` 内，且命令族属于 `mkdir` / `rm`（仅限该目录下具体文件）/ `cp` / `mv`。
- **硬拦**：上表三类 + 任何落在 `/system`、`/data/adb`、`/data/user_de`、`/dev/block` 的写操作 + 管道末端为解释器（`sh`、`bash`、`eval`）。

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

服务进程 pid 30015，02:38 手动拉起，至 04:44 存活约 2 小时 6 分钟，跨越多次熄屏与唤醒周期，期间无重启；`dumpsys deviceidle get deep = ACTIVE`、`get screen = true`。未做 10 分钟连续采样，上述跨熄屏存活已可判定 binder 稳定。

## 六、边界

- 不解 BL、不碰 GhostLock、不刷 boot；「点击安装」在 BL 锁定设备上不提供执行入口。
- 诊断页「内核模块已进，但 SU 守护没起来（/dev/dfm6 存在，未扫到 ksud）」为旧现场，封存，不作回归项。

_脱敏版，2026-11-29 设备端实测；未含 IP、配对端口、配对码、设备序列号。_
