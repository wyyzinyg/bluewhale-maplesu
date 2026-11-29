package com.maplesu.core.ui.screen.flash

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.maplesu.core.R
import com.maplesu.core.ui.LocalUiMode
import com.maplesu.core.ui.UiMode
import com.maplesu.core.ui.theme.miuixDialogColor
import top.yukonga.miuix.kmp.basic.Text as MiuixText
import top.yukonga.miuix.kmp.basic.TextButton as MiuixTextButton
import top.yukonga.miuix.kmp.overlay.OverlayDialog
import top.yukonga.miuix.kmp.theme.MiuixTheme

/** 10 秒倒计时；取消只停自动重启，立即重启先撤销服务端定时器。 */
@Composable
internal fun AutoRebootDialog(
    seconds: Int,
    onCancel: () -> Unit,
    onRebootNow: () -> Unit,
) {
    val title = stringResource(R.string.install_auto_reboot_title, seconds)
    val body = stringResource(R.string.install_auto_reboot_message)
    when (LocalUiMode.current) {
        UiMode.Material -> AlertDialog(
            onDismissRequest = onCancel,
            title = { Text(title) },
            text = { Text(body) },
            confirmButton = {
                TextButton(onClick = onRebootNow) { Text(stringResource(R.string.install_auto_reboot_immediate)) }
            },
            dismissButton = {
                TextButton(onClick = onCancel) { Text(stringResource(R.string.install_auto_reboot_cancel)) }
            },
        )
        UiMode.Miuix -> OverlayDialog(
            show = true,
            backgroundColor = miuixDialogColor(),
            onDismissRequest = onCancel,
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                MiuixText(
                    title,
                    color = MiuixTheme.colorScheme.onSurface,
                )
                MiuixText(body, color = MiuixTheme.colorScheme.onSurfaceVariantSummary)
                MiuixTextButton(
                    text = stringResource(R.string.install_auto_reboot_immediate),
                    onClick = onRebootNow,
                    modifier = Modifier.fillMaxWidth().padding(top = 4.dp),
                )
                MiuixTextButton(
                    text = stringResource(R.string.install_auto_reboot_cancel),
                    onClick = onCancel,
                    modifier = Modifier.fillMaxWidth(),
                )
            }
        }
    }
}
