#!/usr/bin/env python3
"""32757：能力中心 v2（控制台换行/展开 + 每日体检）+ 首页安装入口按 BL 锁降级。

三件事，都是 32756 验收时暴露出来的：
  1. 结果区复用了通用文本组件（带省略号、长行不换行），`id` 的 groups 被截成
     `1004(inp…`。这里换成专用控制台行：等宽字体、强制换行、不省略。
  2. 新增「每日体检」：binder / 授权 / 通道身份 / 导出目录 / 系统版本变化，
     五项一次跑完，结果带 ✔ ✘ • 前缀；系统版本快照存 prefs，变了就提示。
  3. 首页「点击安装」在 BL 锁定的设备上会把人带进刷 boot 的路子。改为：
     标题「未安装（当前设备 BL 已锁定）」、副文说明不可用，点击只弹说明对话框，
     没有任何执行入口。
"""
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "src").resolve()

SCREEN = "manager/src/main/java/dev/maplesu/manager/capability/CapabilityCenterScreen.kt"
VM = "manager/src/main/java/dev/maplesu/manager/capability/CapabilityCenterViewModel.kt"
RES_ZH = "manager/src/main/res/values-zh-rCN/maplesu_capability.xml"
RES_EN = "manager/src/main/res/values/maplesu_capability.xml"
RES_ZH2 = "manager/src/main/res/values-zh-rCN/maplesu_install_lock.xml"
RES_EN2 = "manager/src/main/res/values/maplesu_install_lock.xml"
HOME_STATE = "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeUiState.kt"
HOME_VM = "manager/src/main/java/com/maplesu/core/ui/viewmodel/HomeViewModel.kt"
HOME_SCREEN = "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeScreen.kt"
HOME_MIUIX = "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeMiuix.kt"
HOME_MATERIAL = "manager/src/main/java/com/maplesu/core/ui/screen/home/HomeMaterial.kt"
GRADLE = "manager/build.gradle.kts"

failures = []


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def patch(rel, old, new, label, count=1):
    p = ROOT / rel
    if not p.is_file():
        failures.append(f"{rel}: 文件不存在（{label}）")
        return
    t = p.read_text(encoding="utf-8")
    if new in t:
        print(f"skip: {label}（已应用）")
        return
    if old not in t:
        failures.append(f"{rel}: 锚点未命中（{label}）")
        return
    p.write_text(t.replace(old, new, count), encoding="utf-8")
    print(f"patched: {label}")


SCREEN_SRC = r'''package dev.maplesu.manager.capability

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.systemBars
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.LargeFlexibleTopAppBar
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.maplesu.core.R
import com.maplesu.core.ui.LocalUiMode
import com.maplesu.core.ui.UiMode
import com.maplesu.core.ui.component.material.ExpressiveScaffold
import com.maplesu.core.ui.component.material.SegmentedColumn
import com.maplesu.core.ui.component.material.TopBarBackButton
import com.maplesu.core.ui.component.material.expressiveTopAppBarColors
import com.maplesu.core.ui.screen.host.HiddenFlowButton
import com.maplesu.core.ui.screen.host.HiddenFlowText
import com.maplesu.core.ui.theme.LocalEnableBlur
import com.maplesu.core.ui.util.BlurredBar
import com.maplesu.core.ui.util.rememberBlurBackdrop
import top.yukonga.miuix.kmp.basic.Card
import top.yukonga.miuix.kmp.basic.Icon
import top.yukonga.miuix.kmp.basic.IconButton
import top.yukonga.miuix.kmp.basic.MiuixScrollBehavior
import top.yukonga.miuix.kmp.basic.Scaffold
import top.yukonga.miuix.kmp.icon.MiuixIcons
import top.yukonga.miuix.kmp.icon.extended.Back
import top.yukonga.miuix.kmp.blur.layerBackdrop
import top.yukonga.miuix.kmp.theme.MiuixTheme.colorScheme
import top.yukonga.miuix.kmp.utils.overScrollVertical
import top.yukonga.miuix.kmp.utils.scrollEndHaptic
import top.yukonga.miuix.kmp.basic.TopAppBar as MiuixTopAppBar

/**
 * 无 Root 能力中心（#17）。
 *
 * 只做 shell 级（uid 2000 / u:r:shell:s0）的事；所有结果按控制台样式整行换行展示，
 * 带 exit code；读不到就写读不到，不伪装成成功。
 */
@Composable
fun CapabilityCenterScreen(onBack: () -> Unit) {
    val viewModel = viewModel<CapabilityCenterViewModel>()
    val ui by viewModel.uiState.collectAsStateWithLifecycle()
    LifecycleResumeEffect(Unit) {
        viewModel.refresh()
        onPauseOrDispose { }
    }
    when (LocalUiMode.current) {
        UiMode.Miuix -> CapabilityMiuix(ui, viewModel, onBack)
        UiMode.Material -> CapabilityMaterial(ui, viewModel, onBack)
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun CapabilityMaterial(
    ui: CapabilityCenterUi,
    viewModel: CapabilityCenterViewModel,
    onBack: () -> Unit,
) {
    val scrollBehavior = androidx.compose.material3.TopAppBarDefaults.exitUntilCollapsedScrollBehavior(
        androidx.compose.material3.rememberTopAppBarState(),
    )
    ExpressiveScaffold(
        topBar = {
            LargeFlexibleTopAppBar(
                navigationIcon = { TopBarBackButton(onClick = onBack) },
                title = { Text(stringResource(R.string.capability_title)) },
                colors = expressiveTopAppBarColors(),
                windowInsets = WindowInsets.safeDrawing.only(WindowInsetsSides.Top + WindowInsetsSides.Horizontal),
                scrollBehavior = scrollBehavior,
            )
        },
        contentWindowInsets = WindowInsets.safeDrawing,
    ) { padding ->
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .nestedScroll(scrollBehavior.nestedScrollConnection),
            verticalArrangement = Arrangement.spacedBy(13.dp),
        ) {
            item {
                SegmentedColumn(
                    modifier = Modifier.padding(horizontal = 16.dp),
                    content = listOf { CapabilityBody(ui, viewModel) },
                )
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun CapabilityMiuix(
    ui: CapabilityCenterUi,
    viewModel: CapabilityCenterViewModel,
    onBack: () -> Unit,
) {
    val scrollBehavior = MiuixScrollBehavior()
    val backdrop = rememberBlurBackdrop(LocalEnableBlur.current)
    Scaffold(
        topBar = {
            BlurredBar(backdrop) {
                MiuixTopAppBar(
                    color = if (backdrop != null) Color.Transparent else colorScheme.surface,
                    title = stringResource(R.string.capability_title),
                    navigationIcon = {
                        IconButton(onClick = onBack) {
                            Icon(
                                MiuixIcons.Back,
                                contentDescription = stringResource(R.string.ui_d_back),
                                tint = colorScheme.onSurface,
                            )
                        }
                    },
                    scrollBehavior = scrollBehavior,
                )
            }
        },
        popupHost = { },
        contentWindowInsets = WindowInsets.systemBars.only(WindowInsetsSides.Horizontal),
    ) { innerPadding ->
        Box(modifier = if (backdrop != null) Modifier.layerBackdrop(backdrop) else Modifier) {
            LazyColumn(
                modifier = Modifier
                    .fillMaxHeight()
                    .scrollEndHaptic()
                    .overScrollVertical()
                    .nestedScroll(scrollBehavior.nestedScrollConnection)
                    .padding(horizontal = 12.dp),
                contentPadding = innerPadding,
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                item {
                    Card(modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(4.dp)) { CapabilityBody(ui, viewModel) }
                    }
                }
            }
        }
    }
}

@Composable
private fun CapabilityBody(ui: CapabilityCenterUi, viewModel: CapabilityCenterViewModel) {
    var command by rememberSaveable { mutableStateOf("") }
    val deviceTitle = stringResource(R.string.capability_preset_device)
    val appsTitle = stringResource(R.string.capability_preset_apps)
    val batteryTitle = stringResource(R.string.capability_preset_battery)
    val selfTestTitle = stringResource(R.string.capability_selftest)
    val healthTitle = stringResource(R.string.capability_health)
    val customTitle = stringResource(R.string.capability_custom)
    val runTitle = stringResource(R.string.capability_run)
    val resultTitle = stringResource(R.string.capability_result)

    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        StatusLine(
            stringResource(R.string.capability_service),
            stringResource(if (ui.running) R.string.capability_on else R.string.capability_off),
        )
        StatusLine(
            stringResource(R.string.capability_permission),
            stringResource(if (ui.granted) R.string.capability_ready else R.string.capability_denied),
        )
        if (!ui.granted) {
            HiddenFlowButton(
                stringResource(R.string.capability_request),
                viewModel::requestPermission,
                Modifier.fillMaxWidth(),
                enabled = ui.running && !ui.busy,
                primary = true,
            )
        }
        HiddenFlowButton(
            healthTitle,
            { viewModel.runHealthCheck(healthTitle) },
            Modifier.fillMaxWidth(),
            enabled = ui.running && !ui.busy,
            primary = ui.granted,
        )
        HiddenFlowButton(
            selfTestTitle,
            { viewModel.runCommand(selfTestTitle, "id") },
            Modifier.fillMaxWidth(),
            enabled = ui.granted && !ui.busy,
        )

        HiddenFlowText(stringResource(R.string.capability_presets), secondary = true)
        HiddenFlowButton(
            deviceTitle,
            { viewModel.runCommand(deviceTitle, "getprop ro.product.model; getprop ro.build.version.release; getprop ro.build.version.security_patch") },
            Modifier.fillMaxWidth(),
            enabled = ui.granted && !ui.busy,
        )
        HiddenFlowButton(
            appsTitle,
            { viewModel.runCommand(appsTitle, "pm list packages -3 | wc -l") },
            Modifier.fillMaxWidth(),
            enabled = ui.granted && !ui.busy,
        )
        HiddenFlowButton(
            batteryTitle,
            { viewModel.runCommand(batteryTitle, "dumpsys battery | grep -E 'level|status|temperature'") },
            Modifier.fillMaxWidth(),
            enabled = ui.granted && !ui.busy,
        )

        HiddenFlowText(customTitle, secondary = true)
        OutlinedTextField(
            value = command,
            onValueChange = { command = it },
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
            placeholder = { Text(stringResource(R.string.capability_custom_hint)) },
        )
        HiddenFlowButton(
            runTitle,
            { viewModel.runCommand(customTitle, command) },
            Modifier.fillMaxWidth(),
            enabled = ui.granted && !ui.busy && command.isNotBlank(),
        )

        if (ui.output.isNotEmpty()) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                HiddenFlowText(ui.outputTitle.ifBlank { resultTitle }, secondary = true)
                HiddenFlowText(
                    stringResource(R.string.capability_copy),
                    Modifier.clickable { viewModel.copyOutput() },
                    secondary = true,
                )
            }
            val collapsed = !ui.outputExpanded && ui.output.size > 10
            val shown = if (collapsed) ui.output.take(8) else ui.output
            shown.forEach { line -> ConsoleLine(line) }
            if (collapsed) {
                HiddenFlowButton(
                    stringResource(R.string.capability_expand, ui.output.size),
                    viewModel::expandOutput,
                    Modifier.fillMaxWidth(),
                )
            } else if (ui.outputExpanded && ui.output.size > 10) {
                HiddenFlowButton(
                    stringResource(R.string.capability_collapse),
                    viewModel::collapseOutput,
                    Modifier.fillMaxWidth(),
                )
            }
        } else {
            HiddenFlowText(stringResource(R.string.capability_empty), secondary = true)
        }
    }
}

/** 控制台行：等宽、强制换行、不省略，长行整段可读。 */
@Composable
private fun ConsoleLine(text: String) {
    Text(
        text = text,
        modifier = Modifier.fillMaxWidth(),
        softWrap = true,
        overflow = TextOverflow.Clip,
        fontFamily = FontFamily.Monospace,
        fontSize = 12.sp,
        lineHeight = 17.sp,
        color = MaterialTheme.colorScheme.onSurface,
    )
}

@Composable
private fun StatusLine(label: String, value: String) {
    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        HiddenFlowText(label, secondary = true)
        HiddenFlowText(value, maxLines = 2)
    }
}
'''

VM_SRC = r'''package dev.maplesu.manager.capability

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.widget.Toast
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.maplesu.core.R
import com.maplesu.core.ksuApp
import dev.maplesu.manager.jailbreak.ShizukuAccess
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import me.yuki.fina.adbroot.core.ShizukuShell

/** 无 Root 能力中心状态：只暴露事实（服务在不在、授权有没有、命令输出了什么）。 */
data class CapabilityCenterUi(
    val running: Boolean = false,
    val granted: Boolean = false,
    val busy: Boolean = false,
    val outputTitle: String = "",
    val output: List<String> = emptyList(),
    val outputExpanded: Boolean = false,
)

/**
 * Shizuku shell 通道（#17）。
 *
 * 通道身份 = uid 2000 / u:r:shell:s0，等价 adb shell；拿不到 root，
 * 所以这里只做应用/设置/设备信息的读取与 shell 级可逆操作。
 */
class CapabilityCenterViewModel : ViewModel() {

    private val _uiState = MutableStateFlow(CapabilityCenterUi())
    val uiState: StateFlow<CapabilityCenterUi> = _uiState.asStateFlow()

    private val shell by lazy { runCatching { ShizukuShell() }.getOrNull() }

    fun refresh() {
        val state = ShizukuAccess.state()
        _uiState.update { it.copy(running = state.running, granted = state.granted) }
    }

    fun requestPermission() {
        runCatching { ShizukuAccess.requestPermission() }
        refresh()
    }

    fun expandOutput() = _uiState.update { it.copy(outputExpanded = true) }

    fun collapseOutput() = _uiState.update { it.copy(outputExpanded = false) }

    /** 执行一条命令；结果原样展示，失败也展示（带 exit code）。 */
    fun runCommand(title: String, command: String) {
        val cmd = command.trim()
        if (cmd.isEmpty() || _uiState.value.busy) return
        _uiState.update {
            it.copy(busy = true, outputTitle = title, output = listOf("$ " + cmd, "…"), outputExpanded = false)
        }
        viewModelScope.launch {
            val lines = withContext(Dispatchers.IO) {
                val channel = shell ?: return@withContext listOf("! shell 通道加载失败（Shizuku API 不在）")
                runCatching {
                    val result = channel.exec(cmd, 25_000)
                    buildList {
                        add("$ " + cmd)
                        if (result.out.isNotBlank()) addAll(result.out.trimEnd().lines())
                        if (result.err.isNotBlank()) addAll(result.err.trimEnd().lines().map { "! " + it })
                        add("exit=" + result.code)
                    }
                }.getOrElse { listOf("! " + (it.message ?: it::class.java.simpleName)) }
            }
            _uiState.update { it.copy(busy = false, output = lines) }
        }
    }

    /** 每日体检：binder / 授权 / 身份 / 导出目录 / 系统版本快照。 */
    fun runHealthCheck(title: String) {
        if (_uiState.value.busy) return
        _uiState.update {
            it.copy(busy = true, outputTitle = title, output = listOf("…"), outputExpanded = false)
        }
        viewModelScope.launch {
            val lines = withContext(Dispatchers.IO) { collectHealth() }
            _uiState.update { it.copy(busy = false, output = lines) }
        }
    }

    private suspend fun collectHealth(): List<String> {
        val out = mutableListOf<String>()
        val state = ShizukuAccess.state()
        out += mark(state.running, "shizuku binder", if (state.running) "alive" else "down")
        out += mark(state.granted, "permission", if (state.granted) "granted" else "not granted")
        val channel = shell
        if (!state.running || !state.granted || channel == null) {
            out += "! 通道不可用，其余检查跳过"
            return out
        }
        val identity = runCatching { channel.exec("id", 15_000) }.getOrNull()
        val idText = identity?.out?.trim().orEmpty()
        out += mark(idText.contains("uid=2000(shell)"), "identity", idText.lineSequence().firstOrNull() ?: "no output")
        val dir = runCatching {
            channel.exec("mkdir -p /sdcard/Download/DSH-Go && test -w /sdcard/Download/DSH-Go && echo ok", 15_000)
        }.getOrNull()
        out += mark(dir?.code == 0 && dir.out.contains("ok"), "export dir", "/sdcard/Download/DSH-Go")
        val version = runCatching {
            channel.exec("getprop ro.build.version.security_patch; uname -r", 15_000)
        }.getOrNull()
        val raw = version?.out?.trim().orEmpty().lines().map { it.trim() }.filter { it.isNotEmpty() }
        val patch = raw.getOrNull(0).orEmpty()
        val kernel = raw.getOrNull(1).orEmpty()
        val prefs = ksuApp.getSharedPreferences("capability_health", Context.MODE_PRIVATE)
        val old = prefs.getString("snapshot", null)
        val now = "patch=$patch kernel=$kernel"
        if (old == null) {
            prefs.edit().putString("snapshot", now).apply()
            out += "• system $now（基线已记录）"
        } else if (old != now) {
            prefs.edit().putString("snapshot", now).apply()
            out += "! system 已变化：$old -> $now，请重新评估"
        } else {
            out += "• system $now（未变化）"
        }
        return out
    }

    private fun mark(ok: Boolean, label: String, detail: String): String =
        (if (ok) "✔ " else "✘ ") + label + ": " + detail

    fun copyOutput() {
        val text = _uiState.value.output.joinToString("\n")
        if (text.isBlank()) return
        runCatching {
            val cm = ksuApp.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            cm.setPrimaryClip(ClipData.newPlainText("BluefishSU", text))
        }.onSuccess {
            Toast.makeText(ksuApp, R.string.capability_copied, Toast.LENGTH_SHORT).show()
        }
    }
}
'''

RES_ZH_ADD = '''    <string name="capability_health">每日体检</string>
    <string name="capability_expand">展开全文（共 %1$d 行）</string>
    <string name="capability_collapse">收起</string>
'''
RES_EN_ADD = '''    <string name="capability_health">Daily health check</string>
    <string name="capability_expand">Show all (%1$d lines)</string>
    <string name="capability_collapse">Collapse</string>
'''

RES_ZH2_SRC = r'''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="install_bl_locked_title">未安装（当前设备 BL 已锁定）</string>
    <string name="install_bl_locked_summary">安装到 boot 需要解锁 BL，本机 BL 锁定，这条路径不可用</string>
    <string name="install_bl_locked_message">安装 BluefishSU 或 Ultra 需要把内核写进 boot / init_boot，这一步只能由 bootloader 放行自签镜像后完成。本机 bootloader 处于锁定状态，不会接受自签镜像，因此这条路径在本机不可用。写入锁定分区的后果是设备无法正常启动，而锁定的 bootloader 不允许刷回，只能通过 9008 授权售后恢复，所以本机不提供任何执行入口。查看设备是否可用其它方案：先在设置页确认工作模式状态；无 root 的 shell 级能力在「无 Root 能力」页可用。</string>
</resources>
'''

RES_EN2_SRC = r'''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="install_bl_locked_title">Not installed (bootloader is locked)</string>
    <string name="install_bl_locked_summary">Installing to boot requires an unlocked bootloader; this device is locked, so this path is unavailable</string>
    <string name="install_bl_locked_message">Installing BluefishSU or Ultra requires writing the kernel into boot / init_boot, which only works when the bootloader accepts a self-signed image. This device bootloader is locked and will not accept one, so this path is unavailable here. Writing to a locked partition leaves the device unable to boot, and a locked bootloader cannot be flashed back; recovery requires authorized 9008 service. No execution entry is provided. To use other options, check the work mode status in Settings; shell-level capabilities without root are available on the No-root capabilities page.</string>
</resources>
'''


def write_file(rel, content, label):
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    print(f"created: {rel} ({p.stat().st_size} B)")


# ── 1. 能力中心 v2：整文件替换 ────────────────────────────────────────────
write_file(SCREEN, SCREEN_SRC, "screen v2")
write_file(VM, VM_SRC, "vm v2")

for rel in (RES_ZH, RES_EN):
    p = ROOT / rel
    t = p.read_text(encoding="utf-8")
    if "capability_health" in t:
        print(f"skip: {rel} 已有体检键")
        continue
    add = RES_ZH_ADD if "zh-rCN" in rel else RES_EN_ADD
    t = t.replace("</resources>", add + "</resources>", 1)
    p.write_text(t, encoding="utf-8")
    print(f"patched: {rel} 体检/展开文案")

write_file(RES_ZH2, RES_ZH2_SRC, "install lock zh")
write_file(RES_EN2, RES_EN2_SRC, "install lock en")

# ── 2. 首页状态加 BL 锁字段 ───────────────────────────────────────────────
patch(
    HOME_STATE,
    """    val isLateLoadMode: Boolean,
""",
    """    val isLateLoadMode: Boolean,
    /** bootloader 是否锁定（`ro.boot.flash.locked=1` / `ro.secureboot.lockstate=locked`）。 */
    val bootloaderLocked: Boolean = false,
""",
    "home state: bootloaderLocked",
)

patch(
    HOME_VM,
    """            isLateLoadMode = probeRoot && runCatching { Natives.isLateLoadMode }.getOrDefault(false),
""",
    """            isLateLoadMode = probeRoot && runCatching { Natives.isLateLoadMode }.getOrDefault(false),
            bootloaderLocked = runCatching {
                com.maplesu.core.ui.util.getSystemProperty("ro.boot.flash.locked") == "1" ||
                    com.maplesu.core.ui.util.getSystemProperty("ro.secureboot.lockstate") == "locked"
            }.getOrDefault(false),
""",
    "home vm: bootloaderLocked",
)

# ── 3. 首页点击：BL 锁 → 说明对话框，不跳安装页 ───────────────────────────
patch(
    HOME_SCREEN,
    """    val actions = HomeActions(
        onInstallClick = { navigator.push(Route.Install) },
""",
    """    val installLockDialog = rememberInfoDialog()
    val installLockTitle = stringResource(R.string.install_bl_locked_title)
    val installLockMessage = stringResource(R.string.install_bl_locked_message)
    val actions = HomeActions(
        onInstallClick = {
            if (statusState.bootloaderLocked && !statusState.isRootAvailable) {
                installLockDialog.show(installLockTitle, installLockMessage)
            } else {
                navigator.push(Route.Install)
            }
        },
""",
    "home screen: locked install dialog",
)

# ── 4. Miuix 卡片文案 ─────────────────────────────────────────────────────
patch(
    HOME_MIUIX,
    """                        title = if (state.managerNotRecognized && state.isRootAvailable) {
                            stringResource(R.string.home_can_install)
                        } else {
                            stringResource(R.string.home_not_installed)
                        },
                        summary = if (state.managerNotRecognized && state.isRootAvailable) {
                            stringResource(R.string.home_can_install_summary)
                        } else {
                            stringResource(R.string.home_click_to_install)
                        },
""",
    """                        title = when {
                            state.managerNotRecognized && state.isRootAvailable -> stringResource(R.string.home_can_install)
                            state.bootloaderLocked && !state.isRootAvailable -> stringResource(R.string.install_bl_locked_title)
                            else -> stringResource(R.string.home_not_installed)
                        },
                        summary = when {
                            state.managerNotRecognized && state.isRootAvailable -> stringResource(R.string.home_can_install_summary)
                            state.bootloaderLocked && !state.isRootAvailable -> stringResource(R.string.install_bl_locked_summary)
                            else -> stringResource(R.string.home_click_to_install)
                        },
""",
    "miuix: locked copy",
)

# ── 5. Material 状态卡文案 ────────────────────────────────────────────────
patch(
    HOME_MATERIAL,
    """            notInstalled && state.managerNotRecognized && state.isRootAvailable ->
                stringResource(R.string.home_can_install)
            notInstalled -> stringResource(R.string.home_not_installed)
""",
    """            notInstalled && state.managerNotRecognized && state.isRootAvailable ->
                stringResource(R.string.home_can_install)
            notInstalled && state.bootloaderLocked && !state.isRootAvailable ->
                stringResource(R.string.install_bl_locked_title)
            notInstalled -> stringResource(R.string.home_not_installed)
""",
    "material: locked title",
)
patch(
    HOME_MATERIAL,
    """            notInstalled && state.managerNotRecognized && state.isRootAvailable ->
                stringResource(R.string.home_can_install_summary)
            // 2026-10-14 用户定：没 root 时也显示原版「点击安装」，别再弹说明挡路
            notInstalled -> stringResource(R.string.home_click_to_install)
""",
    """            notInstalled && state.managerNotRecognized && state.isRootAvailable ->
                stringResource(R.string.home_can_install_summary)
            notInstalled && state.bootloaderLocked && !state.isRootAvailable ->
                stringResource(R.string.install_bl_locked_summary)
            // 2026-10-14 用户定：没 root 时也显示原版「点击安装」，别再弹说明挡路
            notInstalled -> stringResource(R.string.home_click_to_install)
""",
    "material: locked summary",
)

# ── 6. 版本 ───────────────────────────────────────────────────────────────
p = ROOT / GRADLE
if not p.is_file():
    failures.append(f"{GRADLE}: 文件不存在（版本）")
else:
    t = p.read_text(encoding="utf-8")
    code = re.search(r"versionCode\s*=\s*(\d+)", t)
    if not code:
        failures.append(f"{GRADLE}: 找不到 versionCode")
    else:
        current = int(code.group(1))
        if current == 32757:
            print("skip: 版本已是 32757/3.22.18-bw")
        elif current == 32756:
            t = re.sub(r"versionCode\s*=\s*\d+", "versionCode = 32757", t, count=1)
            t = re.sub(r'versionName\s*=\s*"[^"]+"', 'versionName = "3.22.18-bw"', t, count=1)
            p.write_text(t, encoding="utf-8")
            print("bump 32756/3.22.17-bw -> 32757/3.22.18-bw")
        else:
            failures.append(f"{GRADLE}: 版本既不是 32756 也不是 32757（实际 {current}）")

if failures:
    print("\n补丁失败：", file=sys.stderr)
    for item in failures:
        print(" - " + item, file=sys.stderr)
    sys.exit(1)
print("\nOK: 32757 能力中心 v2 + BL 锁安装降级 全部命中")
