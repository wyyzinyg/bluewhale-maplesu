#!/usr/bin/env python3
"""32756：无 Root 能力中心（#17）——把 Shizuku 的 shell 通道接进 UI。

背景：K60（BL 锁 + 2026-05 补丁）没有零风险的 root 路，内核半边能起、用户态落不下。
能做事的通道只剩 Shizuku（uid 2000 / u:r:shell:s0）。32756 把它做成一个独立页面：

  - 状态：服务是否运行、本应用是否已授权；
  - 「申请授权」「通道自检」两个动作，自检直接跑 `id` 看真实身份；
  - 三条预设命令（设备信息 / 第三方应用数 / 电池状态）与自定义命令输入；
  - 结果按行展示、可一键复制，并带 exit code，不假装成功。

入口：设置页「无 Root 能力」一行（通用 section，两模式都显示）。
"""
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "src").resolve()

ROUTES = "manager/src/main/java/com/maplesu/core/ui/navigation3/Routes.kt"
MAIN = "manager/src/main/java/com/maplesu/core/ui/MainActivity.kt"
POLICY = "manager/src/main/java/dev/maplesu/manager/workmode/ui/SettingsModePolicy.kt"
SETTINGS_SCREEN = "manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsScreen.kt"
SETTINGS_STATE = "manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsUiState.kt"
MATERIAL = "manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsMaterial.kt"
MIUIX = "manager/src/main/java/com/maplesu/core/ui/screen/settings/SettingsMiuix.kt"
GRADLE = "manager/build.gradle.kts"
SCREEN_NEW = "manager/src/main/java/dev/maplesu/manager/capability/CapabilityCenterScreen.kt"
VM_NEW = "manager/src/main/java/dev/maplesu/manager/capability/CapabilityCenterViewModel.kt"
RES_ZH = "manager/src/main/res/values-zh-rCN/maplesu_capability.xml"
RES_EN = "manager/src/main/res/values/maplesu_capability.xml"

failures = []


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def write(rel: str, text: str) -> None:
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def patch(rel: str, old: str, new: str, label: str, count: int = 1) -> None:
    path = ROOT / rel
    if not path.is_file():
        failures.append(f"{rel}: 文件不存在（{label}）")
        return
    text = path.read_text(encoding="utf-8")
    if new in text:
        print(f"skip: {label}（已应用）")
        return
    if old not in text:
        failures.append(f"{rel}: 锚点未命中（{label}）")
        return
    path.write_text(text.replace(old, new, count), encoding="utf-8")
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
import androidx.compose.ui.unit.dp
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
 * 本机没有可用的 root：这里只做 shell 级（uid 2000 / u:r:shell:s0）的事，
 * 所有结果都带 exit code 原样展示，读不到就写读不到，不伪装成成功。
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
            selfTestTitle,
            { viewModel.runCommand(selfTestTitle, "id") },
            Modifier.fillMaxWidth(),
            enabled = ui.granted && !ui.busy,
            primary = ui.granted,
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
            ui.output.forEach { line -> HiddenFlowText(line, secondary = true) }
        } else {
            HiddenFlowText(stringResource(R.string.capability_empty), secondary = true)
        }
    }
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

    /** 执行一条命令；结果原样展示，失败也展示（带 exit code）。 */
    fun runCommand(title: String, command: String) {
        val cmd = command.trim()
        if (cmd.isEmpty() || _uiState.value.busy) return
        _uiState.update { it.copy(busy = true, outputTitle = title, output = listOf("$ " + cmd, "...")) }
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

RES_ZH_SRC = r'''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="capability_title">无 Root 能力</string>
    <string name="capability_entry_summary">用 Shizuku 的 shell 权限查看设备、应用与设置</string>
    <string name="capability_service">Shizuku 服务</string>
    <string name="capability_permission">本应用授权</string>
    <string name="capability_on">运行中</string>
    <string name="capability_off">未运行</string>
    <string name="capability_ready">已授权</string>
    <string name="capability_denied">未授权</string>
    <string name="capability_request">申请授权</string>
    <string name="capability_selftest">通道自检（id）</string>
    <string name="capability_presets">预设命令</string>
    <string name="capability_preset_device">设备信息</string>
    <string name="capability_preset_apps">第三方应用数量</string>
    <string name="capability_preset_battery">电池状态</string>
    <string name="capability_custom">自定义命令</string>
    <string name="capability_custom_hint">例如 pm list packages -3</string>
    <string name="capability_run">运行</string>
    <string name="capability_result">结果</string>
    <string name="capability_copy">复制</string>
    <string name="capability_copied">结果已复制</string>
    <string name="capability_empty">还没有结果。先确认服务运行并授权，再运行任意一条命令。</string>
</resources>
'''

RES_EN_SRC = r'''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="capability_title">No-root capabilities</string>
    <string name="capability_entry_summary">Use the Shizuku shell channel to inspect device, apps and settings</string>
    <string name="capability_service">Shizuku service</string>
    <string name="capability_permission">App permission</string>
    <string name="capability_on">Running</string>
    <string name="capability_off">Not running</string>
    <string name="capability_ready">Granted</string>
    <string name="capability_denied">Not granted</string>
    <string name="capability_request">Request permission</string>
    <string name="capability_selftest">Channel self-test (id)</string>
    <string name="capability_presets">Preset commands</string>
    <string name="capability_preset_device">Device info</string>
    <string name="capability_preset_apps">Third-party app count</string>
    <string name="capability_preset_battery">Battery status</string>
    <string name="capability_custom">Custom command</string>
    <string name="capability_custom_hint">e.g. pm list packages -3</string>
    <string name="capability_run">Run</string>
    <string name="capability_result">Result</string>
    <string name="capability_copy">Copy</string>
    <string name="capability_copied">Result copied</string>
    <string name="capability_empty">No result yet. Make sure the service is running and permission is granted, then run a command.</string>
</resources>
'''

# ── 1. 路由 ────────────────────────────────────────────────────────────────
patch(
    ROUTES,
    """    @Parcelize
    @Serializable
    data object About : Route
""",
    """    @Parcelize
    @Serializable
    data object About : Route

    /** 无 Root 能力中心（Shizuku shell 通道；不依赖 root）。 */
    @Parcelize
    @Serializable
    data object CapabilityCenter : Route
""",
    "Routes: CapabilityCenter",
)

# ── 2. 导航注册 ────────────────────────────────────────────────────────────
patch(
    MAIN,
    """                            entry<Route.About>(swipeDismiss = swipeDismiss) { AboutScreen() }
""",
    """                            entry<Route.About>(swipeDismiss = swipeDismiss) { AboutScreen() }
                            entry<Route.CapabilityCenter>(swipeDismiss = swipeDismiss) {
                                dev.maplesu.manager.capability.CapabilityCenterScreen(onBack = { navigator.pop() })
                            }
""",
    "MainActivity: entry",
)

# ── 3. 模式策略：新增通用 section ─────────────────────────────────────────
patch(
    POLICY,
    """    /** 通用：检查管理器更新（纯客户端，不需要 root）。 */
    MANAGER_UPDATE,
""",
    """    /** 通用：检查管理器更新（纯客户端，不需要 root）。 */
    MANAGER_UPDATE,

    /** 通用：无 Root 能力中心（Shizuku shell 通道，不需要 root）。 */
    CAPABILITY,
""",
    "policy: section",
)
patch(
    POLICY,
    """    MANAGER_UPDATE_CHECK,
""",
    """    MANAGER_UPDATE_CHECK,
    CAPABILITY_ENTRY,
""",
    "policy: row",
)
patch(
    POLICY,
    """    SettingsSection.MANAGER_UPDATE -> setOf(SettingsRow.MANAGER_UPDATE_CHECK)
""",
    """    SettingsSection.MANAGER_UPDATE -> setOf(SettingsRow.MANAGER_UPDATE_CHECK)
    SettingsSection.CAPABILITY -> setOf(SettingsRow.CAPABILITY_ENTRY)
""",
    "policy: rowsOf",
)
patch(
    POLICY,
    """    SettingsSection.APPEARANCE,
    SettingsSection.MANAGER_UPDATE,
""",
    """    SettingsSection.APPEARANCE,
    SettingsSection.MANAGER_UPDATE,
    SettingsSection.CAPABILITY,
""",
    "policy: dataSources empty",
)
patch(
    POLICY,
    """            SettingsSection.APPEARANCE,
            SettingsSection.MANAGER_UPDATE,
""",
    """            SettingsSection.APPEARANCE,
            SettingsSection.MANAGER_UPDATE,
            SettingsSection.CAPABILITY,
""",
    "policy: common sections",
)

# ── 4. 动作字段与接线 ─────────────────────────────────────────────────────
patch(
    SETTINGS_STATE,
    """    val onOpenWebUiSelfCheck: () -> Unit = {},
""",
    """    val onOpenWebUiSelfCheck: () -> Unit = {},
    /** 打开「无 Root 能力」页（Shizuku shell 通道）。 */
    val onOpenCapability: () -> Unit = {},
""",
    "state: action field",
)
patch(
    SETTINGS_SCREEN,
    """        onOpenWebUiSelfCheck = dropUnlessResumed { navigator.push(Route.WebUiSelfCheck) },
""",
    """        onOpenWebUiSelfCheck = dropUnlessResumed { navigator.push(Route.WebUiSelfCheck) },
        onOpenCapability = dropUnlessResumed { navigator.push(Route.CapabilityCenter) },
""",
    "settings screen: action wiring",
)

# ── 5. 两套皮肤的入口行 ────────────────────────────────────────────────────
patch(
    MATERIAL,
    """                SegmentedColumn(
                    modifier = GroupPadding,
                    content = listOf {
                        ArrowRowMaterial(
                            title = stringResource(R.string.ui_d_appearance_title),
""",
    """                if (modePolicy.shows(SettingsSection.CAPABILITY)) {
                    SegmentedColumn(
                        modifier = GroupPadding,
                        content = listOf {
                            ArrowRowMaterial(
                                title = stringResource(R.string.capability_title),
                                summary = stringResource(R.string.capability_entry_summary),
                                icon = Icons.Filled.Terminal,
                                onClick = actions.onOpenCapability,
                            )
                        },
                    )
                }

                SegmentedColumn(
                    modifier = GroupPadding,
                    content = listOf {
                        ArrowRowMaterial(
                            title = stringResource(R.string.ui_d_appearance_title),
""",
    "material: capability row",
)
patch(
    MIUIX,
    """                item(key = "appearance-entry") {
""",
    """                if (modePolicy.shows(SettingsSection.CAPABILITY)) {
                    item(key = "capability-entry") {
                        SettingsCardMiuix(Modifier.animateItem(fadeInSpec = tween(120), placementSpec = tween(160), fadeOutSpec = null)) {
                            ArrowRowMiuix(
                                title = stringResource(R.string.capability_title),
                                summary = stringResource(R.string.capability_entry_summary),
                                icon = Icons.Rounded.Terminal,
                                onClick = actions.onOpenCapability,
                            )
                        }
                    }
                }

                item(key = "appearance-entry") {
""",
    "miuix: capability row",
)

# ── 6. 新文件 ─────────────────────────────────────────────────────────────
for rel, src, label in (
    (SCREEN_NEW, SCREEN_SRC, "new screen"),
    (VM_NEW, VM_SRC, "new viewmodel"),
    (RES_ZH, RES_ZH_SRC, "res zh"),
    (RES_EN, RES_EN_SRC, "res en"),
):
    path = ROOT / rel
    if path.is_file() and path.stat().st_size > 0:
        print(f"skip: {label}（已存在）")
    else:
        write(rel, src)
        print(f"created: {rel} ({path.stat().st_size} B)")

# ── 7. 版本 ───────────────────────────────────────────────────────────────
gradle_path = ROOT / GRADLE
if not gradle_path.is_file():
    failures.append(f"{GRADLE}: 文件不存在（版本）")
else:
    text = gradle_path.read_text(encoding="utf-8")
    code = re.search(r"versionCode\s*=\s*(\d+)", text)
    name = re.search(r'versionName\s*=\s*"([^"]+)"', text)
    if not code or not name:
        failures.append(f"{GRADLE}: 找不到 versionCode/versionName")
    else:
        current = int(code.group(1))
        if current in (32756,):
            print("skip: 版本已是 32756/3.22.17-bw")
        elif current == 32755:
            text = re.sub(r"versionCode\s*=\s*\d+", "versionCode = 32756", text, count=1)
            text = re.sub(r'versionName\s*=\s*"[^"]+"', 'versionName = "3.22.17-bw"', text, count=1)
            gradle_path.write_text(text, encoding="utf-8")
            print("bump 32755/3.22.16-bw -> 32756/3.22.17-bw")
        else:
            failures.append(f"{GRADLE}: 版本既不是 32755 也不是 32756（实际 {current}）")

if failures:
    print("\n补丁失败：", file=sys.stderr)
    for item in failures:
        print(" - " + item, file=sys.stderr)
    sys.exit(1)
print("\nOK: 32756 无 Root 能力中心补丁全部命中")
