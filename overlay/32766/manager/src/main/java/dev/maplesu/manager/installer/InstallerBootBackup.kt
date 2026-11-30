package dev.maplesu.manager.installer

import android.content.ContentValues
import android.content.Context
import android.os.Bundle
import android.provider.MediaStore
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * 把安装事务已经捕获的原分区镜像再导出一份到公共 Download。
 *
 * 服务端 `pre/<partition>.img` 是私有回滚副本；这里给用户一份能进 fastboot 刷回的
 * 公共文件。路径固定为 `Download/BluefishSU/backup/`，文件名带分区和时间戳。
 */
internal object InstallerBootBackup {
    fun export(context: Context, prepared: Bundle, partition: String): String? = runCatching {
        val directory = prepared.getString("backupDirectory")?.takeIf(String::isNotBlank) ?: return@runCatching null
        val source = File(directory, "$partition.img").takeIf(File::isFile) ?: return@runCatching null
        val stamp = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date())
        val name = "bluefishsu-$partition-$stamp.img"
        val values = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, name)
            put(MediaStore.Downloads.MIME_TYPE, "application/octet-stream")
            put(MediaStore.Downloads.RELATIVE_PATH, "Download/BluefishSU/backup")
            put(MediaStore.Downloads.IS_PENDING, 1)
        }
        val resolver = context.contentResolver
        val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
            ?: return@runCatching null
        try {
            resolver.openOutputStream(uri, "w")?.use { output ->
                source.inputStream().use { input -> input.copyTo(output) }
                output.flush()
            } ?: error("INSTALLER_PUBLIC_BACKUP_STREAM_FAILED")
            resolver.update(uri, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null)
            "Download/BluefishSU/backup/$name"
        } catch (error: Throwable) {
            runCatching { resolver.delete(uri, null, null) }
            throw error
        }
    }.getOrElse { throw IllegalStateException("INSTALLER_PUBLIC_BACKUP_FAILED", it) }
}
