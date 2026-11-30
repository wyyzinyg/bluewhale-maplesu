package dev.maplesu.manager.hide

import android.content.Context
import java.io.File

/** Android 侧装配：所有状态都在 app-private，不依赖 root 后端。 */
class HideRuntime(private val context: Context) {
    private val baseDir: File = File(context.filesDir, "hide").apply { mkdirs() }
    val ledger: PathLedger = PathLedger(File(baseDir, "path-ledger.tsv"))
    val trashDir: File = File(baseDir, "trash").apply { mkdirs() }
    val engine: HideEngine = HideEngine(
        ledger = ledger,
        audit = PathAudit(ledger),
        deleter = DeleteEngine(trashDir, ledger, retentionDays = 3),
    )

    fun purgeExpired(): Int = engine.purgeExpired()

    fun auditSelf(): List<AuditItem> = engine.audit(selfRoots())

    /** 只登记自有 cache/files/外部私有目录下的文件；调用方必须传入真实存在路径。 */
    fun recordOwn(path: File, kind: PathKind, level: HideLevel = HideLevel.A0): Boolean {
        if (!path.absolutePath.startsWith(context.filesDir.absolutePath) &&
            !path.absolutePath.startsWith(context.cacheDir.absolutePath) &&
            !path.absolutePath.startsWith((context.getExternalFilesDir(null) ?: context.filesDir).absolutePath) &&
            !path.absolutePath.startsWith("/data/local/tmp/bfsu-")
        ) {
            return false
        }
        return ledger.record(PathEntry(path.absolutePath, context.packageName, kind, level))
    }

    fun selfRoots(): List<File> = listOfNotNull(
        context.cacheDir,
        File(context.filesDir, "logs"),
        File(context.filesDir, "tmp"),
        context.getExternalFilesDir(null),
    )
}
