package com.maplesu.core.ui.screen.home

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.os.SystemClock
import android.widget.Toast
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.clickable
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Card as MaterialCard
import androidx.compose.material3.CardDefaults as MaterialCardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text as MaterialText
import androidx.compose.material3.TextButton as MaterialTextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import com.maplesu.core.R
import com.maplesu.core.ui.LocalUiMode
import com.maplesu.core.ui.UiMode
import com.maplesu.core.ui.theme.materialDialogColor
import com.maplesu.core.ui.theme.miuixDialogColor
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import top.yukonga.miuix.kmp.basic.ButtonDefaults as MiuixButtonDefaults
import top.yukonga.miuix.kmp.basic.Card as MiuixCard
import top.yukonga.miuix.kmp.basic.CardDefaults as MiuixCardDefaults
import top.yukonga.miuix.kmp.basic.Text as MiuixText
import top.yukonga.miuix.kmp.basic.TextButton as MiuixTextButton
import top.yukonga.miuix.kmp.theme.MiuixTheme
import top.yukonga.miuix.kmp.window.WindowBottomSheet

/**
 * Compact home entry + cross-skin bottom sheet. Everything here is readable
 * without root; only the fields reported by the OS/App are shown, never invented.
 */
@Composable
internal fun RootDiagnosticsSection(
    state: HomeUiState,
    onRetry: () -> Unit,
    flat: Boolean = false,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val currentState by rememberUpdatedState(state)
    var showSheet by rememberSaveable { mutableStateOf(false) }
    var snapshot by remember { mutableStateOf<RootDiagnosticsSnapshot?>(null) }
    var loading by remember { mutableStateOf(false) }
    var failure by remember { mutableStateOf<String?>(null) }
    var lastAutoCheck by remember { mutableLongStateOf(0L) }

    fun startCollect(trigger: String, rerunRootCheck: Boolean, openSheet: Boolean = false) {
        if (openSheet) showSheet = true
        if (loading) return
        loading = true
        if (rerunRootCheck) onRetry()
        reportEventNow("diagnostics", trigger, if (rerunRootCheck) "recheck" else "collect")
        scope.launch {
            if (rerunRootCheck) delay(900)
            val result = withContext(Dispatchers.IO) {
                runCatching { collectRootDiagnostics(context, currentState) }
            }
            result.onSuccess {
                snapshot = it
                failure = null
            }.onFailure {
                failure = it.javaClass.simpleName + ": " + it.message
                reportEventNow("diagnostics", "failed", failure.orEmpty())
            }
            loading = false
        }
    }

    fun copyReport() {
        val existing = snapshot
        if (existing != null) {
            deliverRootDiagnosticsReport(context, existing)
            return
        }
        if (loading) return
        loading = true
        scope.launch {
            val result = withContext(Dispatchers.IO) {
                runCatching { collectRootDiagnostics(context, currentState) }
            }
            result.onSuccess {
                snapshot = it
                failure = null
                deliverRootDiagnosticsReport(context, it)
            }.onFailure {
                failure = it.javaClass.simpleName + ": " + it.message
            }
            loading = false
        }
    }

    LaunchedEffect(showSheet) {
        if (showSheet && snapshot == null && !loading) {
            startCollect("open", rerunRootCheck = false)
        }
    }

    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) {
        // Requirement: one recheck after returning from background, debounced by 1s.
        // The scan runs on Dispatchers.IO; the cached hashes keep repeated resumes cheap.
        val now = SystemClock.elapsedRealtime()
        if (now - lastAutoCheck < 1_000L) return@LifecycleEventEffect
        lastAutoCheck = now
        scope.launch {
            delay(1_000)
            startCollect("resume", rerunRootCheck = true)
        }
    }

    when (LocalUiMode.current) {
        UiMode.Miuix -> RootDiagnosticsCardMiuix(
            flat = flat,
            onClick = { showSheet = true },
            onRecheck = { startCollect("card-recheck", rerunRootCheck = true, openSheet = true) },
            onCopy = { copyReport() },
        )
        UiMode.Material -> RootDiagnosticsCardMaterial(
            flat = flat,
            onClick = { showSheet = true },
            onRecheck = { startCollect("card-recheck", rerunRootCheck = true, openSheet = true) },
            onCopy = { copyReport() },
        )
    }

    if (showSheet) {
        RootDiagnosticsSheet(
            snapshot = snapshot,
            loading = loading,
            failure = failure,
            onRecheck = { startCollect("sheet-recheck", rerunRootCheck = true) },
            onCopy = { copyReport() },
            onDismiss = { showSheet = false },
        )
    }
}

private fun deliverRootDiagnosticsReport(context: Context, snapshot: RootDiagnosticsSnapshot) {
    val report = formatRootDiagnosticsReport(snapshot)
    val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
    clipboard.setPrimaryClip(ClipData.newPlainText("BluefishSU diagnostics", report))
    android.util.Log.i("BluefishSU", "Root diagnostics copied by user action")

    Thread {
        val uri = saveRootDiagnosticsToDownloads(context, report)
        (context as? android.app.Activity)?.runOnUiThread {
            Toast.makeText(
                context,
                if (uri == null) context.getString(R.string.root_diagnostics_export_failed)
                else context.getString(R.string.root_diagnostics_copied),
                Toast.LENGTH_LONG,
            ).show()
        } ?: run {
            android.os.Handler(context.mainLooper).post {
                Toast.makeText(
                    context,
                    if (uri == null) context.getString(R.string.root_diagnostics_export_failed)
                    else context.getString(R.string.root_diagnostics_copied),
                    Toast.LENGTH_LONG,
                ).show()
            }
        }
        val send = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_SUBJECT, "BluefishSU Root diagnostics")
            putExtra(Intent.EXTRA_TEXT, report)
            if (uri != null) {
                putExtra(Intent.EXTRA_STREAM, uri)
                clipData = ClipData.newUri(context.contentResolver, "BluefishSU diagnostics", uri)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        runCatching {
            context.startActivity(
                Intent.createChooser(send, context.getString(R.string.root_diagnostics_copy))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            )
        }
    }.start()
}

@Composable
private fun RootDiagnosticsCardMiuix(
    flat: Boolean,
    onClick: () -> Unit,
    onRecheck: () -> Unit,
    onCopy: () -> Unit,
) {
    val colors = if (flat) MiuixCardDefaults.defaultColors(color = Color.Transparent)
    else MiuixCardDefaults.defaultColors()
    MiuixCard(
        modifier = Modifier.fillMaxWidth().testTag("root_diagnostics_card").clickable(onClick = onClick),
        colors = colors,
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            MiuixText(
                text = stringResource(R.string.root_diagnostics_title),
                color = MiuixTheme.colorScheme.onSurface,
                fontSize = MiuixTheme.textStyles.headline1.fontSize,
                fontWeight = FontWeight.Medium,
                modifier = Modifier.fillMaxWidth().testTag("root_diagnostics_card_open"),
            )
            MiuixText(
                text = stringResource(R.string.root_diagnostics_summary),
                color = MiuixTheme.colorScheme.onSurfaceVariantSummary,
                fontSize = MiuixTheme.textStyles.body2.fontSize,
            )
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                MiuixTextButton(
                    text = stringResource(R.string.root_diagnostics_recheck),
                    onClick = onRecheck,
                    colors = MiuixButtonDefaults.textButtonColorsPrimary(),
                    modifier = Modifier.testTag("root_diagnostics_recheck"),
                )
                MiuixTextButton(
                    text = stringResource(R.string.root_diagnostics_copy),
                    onClick = onCopy,
                    colors = MiuixButtonDefaults.textButtonColorsPrimary(),
                    modifier = Modifier.testTag("root_diagnostics_copy"),
                )
            }
        }
    }
}

@Composable
private fun RootDiagnosticsCardMaterial(
    flat: Boolean,
    onClick: () -> Unit,
    onRecheck: () -> Unit,
    onCopy: () -> Unit,
) {
    MaterialCard(
        modifier = Modifier.fillMaxWidth().testTag("root_diagnostics_card").clickable(onClick = onClick),
        colors = MaterialCardDefaults.cardColors(
            containerColor = if (flat) Color.Transparent else MaterialTheme.colorScheme.surfaceContainer,
        ),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            MaterialText(
                text = stringResource(R.string.root_diagnostics_title),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
            )
            MaterialText(
                text = stringResource(R.string.root_diagnostics_summary),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                MaterialTextButton(
                    onClick = onRecheck,
                    modifier = Modifier.testTag("root_diagnostics_recheck"),
                ) { MaterialText(stringResource(R.string.root_diagnostics_recheck)) }
                MaterialTextButton(
                    onClick = onCopy,
                    modifier = Modifier.testTag("root_diagnostics_copy"),
                ) { MaterialText(stringResource(R.string.root_diagnostics_copy)) }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun RootDiagnosticsSheet(
    snapshot: RootDiagnosticsSnapshot?,
    loading: Boolean,
    failure: String?,
    onRecheck: () -> Unit,
    onCopy: () -> Unit,
    onDismiss: () -> Unit,
) {
    val title = stringResource(R.string.root_diagnostics_title)
    when (LocalUiMode.current) {
        UiMode.Miuix -> WindowBottomSheet(
            show = true,
            title = title,
            backgroundColor = miuixDialogColor(),
            onDismissRequest = onDismiss,
        ) {
            RootDiagnosticsContent(
                snapshot = snapshot,
                loading = loading,
                failure = failure,
                onRecheck = onRecheck,
                onCopy = onCopy,
                onDismiss = onDismiss,
                modifier = Modifier.fillMaxWidth().heightIn(max = 620.dp)
                    .verticalScroll(rememberScrollState()).padding(horizontal = 18.dp, vertical = 8.dp),
            )
        }
        UiMode.Material -> ModalBottomSheet(
            onDismissRequest = onDismiss,
            sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
            containerColor = materialDialogColor(),
        ) {
            RootDiagnosticsContent(
                snapshot = snapshot,
                loading = loading,
                failure = failure,
                onRecheck = onRecheck,
                onCopy = onCopy,
                onDismiss = onDismiss,
                modifier = Modifier.fillMaxWidth().heightIn(max = 680.dp)
                    .verticalScroll(rememberScrollState()).padding(horizontal = 18.dp, vertical = 8.dp),
            )
        }
    }
}

@Composable
private fun RootDiagnosticsContent(
    snapshot: RootDiagnosticsSnapshot?,
    loading: Boolean,
    failure: String?,
    onRecheck: () -> Unit,
    onCopy: () -> Unit,
    onDismiss: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(10.dp)) {
        if (loading) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                CircularProgressIndicator(modifier = Modifier.width(20.dp).height(20.dp), strokeWidth = 2.dp)
                MaterialText(
                    text = stringResource(R.string.root_diagnostics_loading),
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        }
        if (failure != null && snapshot == null) {
            MaterialText(
                text = stringResource(R.string.root_diagnostics_failed, failure),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.error,
            )
        }
        if (snapshot != null) {
            SectionTitle(stringResource(R.string.root_diag_conclusion))
            TextBlock(snapshot.colonOrFallback(), MaterialTheme.colorScheme.error)
            SectionTitle(stringResource(R.string.root_diag_manager))
            DiagnosticLine("packageName", snapshot.packageName)
            DiagnosticLine("versionName", snapshot.versionName)
            DiagnosticLine("versionCode", snapshot.versionCode.toString())
            DiagnosticLine("certificate SHA-256", snapshot.certificateSha256)
            DiagnosticLine("APK v2 (0x7109871a)", if (snapshot.hasV2) "true" else "false")
            DiagnosticLine("APK v3 (0xf05368c0)", if (snapshot.hasV3) "true" else "false")
            if (snapshot.signingError != null) DiagnosticLine("signingError", snapshot.signingError)
            DiagnosticLine("assets/ksu_manager_gen2", if (snapshot.gen2Asset) "exists" else "missing")
            DiagnosticLine("apkPath", snapshot.apkPath)

            SectionTitle(stringResource(R.string.root_diag_kernel))
            DiagnosticLine("uname -r", snapshot.kernelRelease)
            DiagnosticLine("KMI", snapshot.kmi)
            DiagnosticLine("/proc/modules", snapshot.modules)
            DiagnosticLine("/dev/dfm6", snapshot.dfm6.toString())
            DiagnosticLine("/dev/dfme0", snapshot.dfme0.toString())
            DiagnosticLine("/dev/dfme1", snapshot.dfme1.toString())
            DiagnosticLine("/dev/dfme2", snapshot.dfme2.toString())
            DiagnosticLine("/data/adb/ksud", snapshot.adbKsud.uiText())
            DiagnosticLine("/data/user_de/0/df.root/ksud", snapshot.userDeKsud.uiText())
            DiagnosticLine("ksud --version", snapshot.ksudVersion)

            SectionTitle(stringResource(R.string.root_diag_runtime))
            DiagnosticLine("ksud process", snapshot.ksudProcess)
            DiagnosticLine("SuReadiness", snapshot.suReadiness)
            DiagnosticLine("isManager", snapshot.isManager.toString())
            DiagnosticLine("isRootAvailable", snapshot.isRootAvailable.toString())
            DiagnosticLine("isLateLoadMode", snapshot.isLateLoadMode.toString())
            DiagnosticLine("HomeEnvironmentFailure", snapshot.environmentFailure)
            DiagnosticLine("hiddenConfirming", snapshot.hiddenConfirming.toString())
            DiagnosticLine("environmentChecking", snapshot.environmentChecking.toString())
            DiagnosticLine("litePending", snapshot.litePending.toString())
            DiagnosticLine("SELinux", snapshot.selinux)
            DiagnosticLine("Seccomp", snapshot.seccomp)

            SectionTitle(stringResource(R.string.root_diag_events) + " (${snapshot.events.size}/50)")
            if (snapshot.events.isEmpty()) {
                TextBlock("(none)", MaterialTheme.colorScheme.onSurfaceVariant)
            } else {
                snapshot.events.forEach { event ->
                    TextBlock(
                        "${formatDiagnosticTimestamp(event.atMillis)}  ${event.stage}  ${event.result}" +
                            if (event.detail.isBlank()) "" else "  ${event.detail}",
                        MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }
        Spacer(Modifier.height(4.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
            MaterialTextButton(onClick = onRecheck) {
                MaterialText(stringResource(R.string.root_diagnostics_recheck))
            }
            MaterialTextButton(onClick = onCopy) {
                MaterialText(stringResource(R.string.root_diagnostics_copy))
            }
            Spacer(Modifier.weight(1f))
            MaterialTextButton(onClick = onDismiss) {
                MaterialText(stringResource(R.string.root_diagnostics_close))
            }
        }
    }
}

@Composable
private fun SectionTitle(text: String) {
    MaterialText(
        text = text,
        style = MaterialTheme.typography.titleSmall,
        fontWeight = FontWeight.SemiBold,
        color = MaterialTheme.colorScheme.primary,
        modifier = Modifier.padding(top = 6.dp),
    )
}

@Composable
private fun TextBlock(text: String, color: Color) {
    MaterialText(
        text = text,
        style = MaterialTheme.typography.bodySmall,
        color = color,
    )
}

@Composable
private fun DiagnosticLine(label: String, value: String) {
    Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.Top) {
        MaterialText(
            text = label,
            modifier = Modifier.width(132.dp),
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        MaterialText(
            text = value,
            modifier = Modifier.weight(1f),
            style = MaterialTheme.typography.bodySmall.copy(
                fontFamily = FontFamily.Monospace,
                fontSize = 12.sp,
            ),
            color = MaterialTheme.colorScheme.onSurface,
        )
    }
}

private fun RootDiagnosticsSnapshot.colonOrFallback(): String =
    conclusion.ifBlank { "No conclusion available." }

private fun RootFileProbe.uiText(): String = if (!exists) {
    "not present"
} else {
    "size=${size ?: "unknown"} · sha256=${sha256 ?: "unreadable"} · executable=$canExecute" +
        if (error == null) "" else " · $error"
}
