package com.maplesu.core.ui.screen.home

import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.Dp
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.maplesu.core.ui.component.maple.*
import com.maplesu.core.ui.LocalUiMode
import com.maplesu.core.ui.UiMode
import com.maplesu.core.R
import com.maplesu.core.ui.component.dialog.rememberInfoDialog
import com.maplesu.core.ui.screen.settings.rememberUltraEnvironmentPanel
import com.maplesu.core.ui.navigation3.Navigator
import com.maplesu.core.ui.navigation3.Route
import com.maplesu.core.ui.viewmodel.HomeViewModel
import dev.maplesu.manager.jailbreak.JailbreakSelectionDialog
import dev.maplesu.manager.workmode.ui.WorkModeSwitchSheet

@Composable
fun HomePager(
    viewModel: HomeViewModel,
    navigator: Navigator,
    bottomInnerPadding: Dp,
    isCurrentPage: Boolean = true,
    authorizedCount: Int? = null,
    moduleEnabledCount: Int? = null,
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val uriHandler = LocalUriHandler.current
    val context = LocalContext.current
    val latestIsCurrentPage by rememberUpdatedState(isCurrentPage)
    val initialResumeHandled = rememberSaveable { mutableStateOf(false) }
    var initialPageEntryHandled by rememberSaveable { mutableStateOf(false) }
    var showJailbreakSelection by rememberSaveable { mutableStateOf(false) }

    val entryFacts by viewModel.entryFacts.collectAsStateWithLifecycle()
    val liteHiddenMasking = entryFacts.hidden.masking
    val hiddenConfirming = entryFacts.hidden.confirming
    val displayState = remember(uiState, liteHiddenMasking, hiddenConfirming) {
        uiState.withHiddenFacts(entryFacts.hidden)
    }

    LaunchedEffect(isCurrentPage) {
        if (isCurrentPage) {
            if (initialPageEntryHandled) viewModel.refresh()
            viewModel.refreshEntryFacts()
            initialPageEntryHandled = true
        }
    }

    LifecycleResumeEffect(Unit) {
        if (initialResumeHandled.value && latestIsCurrentPage) {
            viewModel.refresh()
        }
        viewModel.refreshEntryFacts()
        initialResumeHandled.value = true
        onPauseOrDispose { }
    }

    val suppressEntries = entryFacts.hidden.suppressEntries ||
        displayState.environmentChecking && displayState.litePending
    val workModeEntry = if (suppressEntries) {
        dev.maplesu.manager.workmode.ui.WorkModeEntryPolicy.NONE
    } else {
        entryFacts.workModeEntry
    }
    val workModeSwitch = if (suppressEntries) {
        HomeWorkModeSwitchState.HIDDEN
    } else {
        entryFacts.workModeSwitch
    }

    val brandFacts = homeUltraBrandFacts(workModeSwitch, liteHiddenMasking, hiddenConfirming,
        displayState.environmentMode)
    val aboutShowsModes = !suppressEntries && !hidesModeInfo(brandFacts)
    val ultraVisible = shouldShowUltraBrand(brandFacts)
    val statusState = remember(displayState, ultraVisible) {
        displayState.copy(ultraBrandVisible = ultraVisible)
    }
    val showNoRootEntry = !entryFacts.hidden.masking &&
        !statusState.isManager &&
        !statusState.isLateLoadMode &&
        !statusState.litePending &&
        (!entryFacts.hidden.confirming || statusState.environmentFailure != null)
    val ultraEnvironment = rememberUltraEnvironmentPanel(
        visible = ultraVisible,
        upgradeAllowed = workModeSwitch.blocked == HomeWorkModeSwitchBlock.NONE,
        foreground = isCurrentPage,
    )
    val ultra = rememberUltraWordmarkState(
        visible = ultraVisible,
        foreground = isCurrentPage && navigator.current() in listOf(Route.Main, Route.Home),
    )

    val actions = HomeActions(
        // 修补镜像不需要 root，也不写当前分区：BL 锁定、无 root 时只是不能“直接安装”。
        // 入口必须照常进安装页，由安装页自己隐藏写入按钮并保留“选择镜像 → 修补 → 导出”。
        onInstallClick = {
            navigator.push(Route.Install)
        },
        onOpenUrl = uriHandler::openUri,
        onJailbreakClick = { showJailbreakSelection = true },
        onEnvironmentRetry = viewModel::refresh,
        onManageModules = { navigator.push(Route.Module) },
        onFeedbackClick = { openFeedbackInBrowser(context) },
    )
    var showWorkModeSheet by rememberSaveable { mutableStateOf(false) }
    val jailbreakModeDialog = rememberInfoDialog()
    val jailbreakModeTitle = stringResource(R.string.work_mode_switch_button)
    val jailbreakModeMessage = stringResource(R.string.work_mode_jailbreak_blocked)
    val onOpenWorkMode: () -> Unit = {
        if (workModeSwitch.blocked == HomeWorkModeSwitchBlock.JAILBREAK_ACTIVE) {
            jailbreakModeDialog.show(jailbreakModeTitle, jailbreakModeMessage)
        } else if (workModeSwitch.enabled) {
            showWorkModeSheet = true
        }
    }

    WorkModeSwitchSheet(
        show = showWorkModeSheet && !suppressEntries && workModeSwitch.enabled,
        onDismiss = { showWorkModeSheet = false },
    )

    com.maplesu.core.ui.util.ManagerUpdatePrompt(
        state = statusState,
        onOpenUrl = actions.onOpenUrl,
    )

    CompositionLocalProvider(
        com.maplesu.core.theme.LocalThemeHomeForeground provides isCurrentPage,
        LocalThemeHomeCounts provides ThemeHomeCounts(authorizedCount,moduleEnabledCount),
    ) {
    when (LocalUiMode.current) {
        UiMode.Miuix -> HomePagerMiuix(
            state = statusState,
            ultra = ultra,
            aboutShowsModes = aboutShowsModes,
            ultraEnvironment = ultraEnvironment.takeIf { ultraVisible },
            actions = actions,
            bottomInnerPadding = bottomInnerPadding,
            workModeEntry = workModeEntry,
            onOpenWorkMode = onOpenWorkMode,
            workModeSwitch = workModeSwitch,
            showNoRootEntry = showNoRootEntry,
        )

        UiMode.Material -> HomePagerMaterial(
            state = statusState,
            ultra = ultra,
            aboutShowsModes = aboutShowsModes,
            ultraEnvironment = ultraEnvironment.takeIf { ultraVisible },
            actions = actions,
            bottomInnerPadding = bottomInnerPadding,
            workModeEntry = workModeEntry,
            onOpenWorkMode = onOpenWorkMode,
            workModeSwitch = workModeSwitch,
        )
    }
    }
}
