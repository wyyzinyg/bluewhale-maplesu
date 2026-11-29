# K60 认主失败根因：证书长度上限（2026-11-29）

## 结论

KernelSU 内核在 `search_manager` 阶段校验证书时，用栈上 1024 字节缓冲装证书；我们自己的发布证书 DER 是 **1355 字节**，`#define CERT_MAX_LENGTH 1024` 直接判死，函数返回 false，`ksu_manager_apk_gen()` 恒为 -1。管理器因此永远进不了「已运行」。

不是包名问题、不是 `EXPECTED_SIZE2/HASH2` 宏名问题、不是签名块 v2/v3 选择问题。

## 证据链

1. dmesg（模块 32650，包名 com.blue.whale.mask）：
   - `KernelSU: Searching manager com.blue.whale.mask...`
   - `KernelSU: cert length overlimit`（连续两次）
   - `KernelSU: Found manager base.apk at path: /data/app/~~02gba…/base.apk, manager gen: -1`
2. 源码 `applied/kernel/manager/apk_sign.c`：
   - 顺序是先 `certificate_size != expected_size` 静默返回，再 `certificate_size > CERT_MAX_LENGTH` 打日志。
   - 出现 overlimit 说明尺寸比较已通过 → `EXPECTED_SIZE=1355` 注入正确。
   - 真正卡住的是 1024 上限。
3. 证书实测：`openssl pkcs12 -legacy … | openssl x509 -outform DER | wc -c` = 1355；apksigner 证书 SHA-256 = `863878da…4581`，与内核常量一致。

## 修法与其代价

- 直接放大 `CERT_MAX_LENGTH` 到 2048：编译失败。`char cert[CERT_MAX_LENGTH]` 在栈上，实测栈帧 2240 字节，撞 `-Wframe-larger-than=2048`（`error: stack frame size (2240) exceeds limit (2048) in 'check_block'`）。
- 采用：证书缓冲改 `kvmalloc(certificate_size, GFP_KERNEL)` 动态分配，`kvfree` 释放；上限改 4096 仅作合理性保护，并加 `#if CERT_MAX_LENGTH < 1400` 编译期自检。栈上不再放大数组。
- 代价：`check_block` 多一次小分配（1355 字节，走 kmalloc），只在认主扫描时发生一次，可忽略。

## 仍未修

- `jailbreak-providers/build.py` 的 `ROOT_CANARY_HELPER_PATH` 仍硬编码 `dev.maplesu.manager`，payload 的 `.so` 里有旧包名残留；CI 包名断言只覆盖 `*.ko`。已证伪为本轮 gen -1 的原因，但仍是待清债。
- `apkSigningV3=false`、诊断页 `certificateSha256=unavailable` 仍在；与本次认主无关。

## 验证口径

装 32759 → 月虹重跑一次（重启后同样）→ `dmesg | grep -i "Found manager"` 应出现 `manager gen: N`（N≥1），且不再有 `cert length overlimit`；首页 Root 卡应转为「已运行」。
