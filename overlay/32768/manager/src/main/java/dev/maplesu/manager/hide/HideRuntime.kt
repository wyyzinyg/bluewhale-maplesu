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

    /**
     * 模块卡面功能已下架；清掉旧版本留在 filesDir/module_cards 的自定义图，
     * 避免旧卡面被备份/迁移带走。只删本应用私有目录，失败不阻断启动。
     */
    fun purgeLegacyModuleCards(): Boolean = runCatching {
        val dir = File(context.filesDir, "module_cards")
        !dir.exists() || dir.deleteRecursively()
    }.getOrDefault(false)

    fun auditSelf(): List<AuditItem> = engine.audit(selfRoots())

    /** 只登记自有 cache/files/外部私有目录下的文件；调用方必须传入真实存在路径。 */
    fun recordOwn(path: File, kind: PathKind, level: HideLevel = HideLevel.A0): Boolean {
        val canonical = runCatching { path.canonicalPath }.getOrNull() ?: return false
        val roots = listOf(
            context.filesDir,
            context.cacheDir,
            context.getExternalFilesDir(null) ?: context.filesDir,
        ).mapNotNull { runCatching { it.canonicalPath }.getOrNull() }
        val inOwnRoot = roots.any { within(it, canonical) }
        // /data/local/tmp 不是应用私有目录；A0 一律不登记，A1 才允许自有 bfsu- 前缀。
        val inTmp = level != HideLevel.A0 && canonical.startsWith("/data/local/tmp/bfsu-")
        if (!inOwnRoot && !inTmp) return false
        return ledger.record(PathEntry(canonical, context.packageName, kind, level))
    }

    private fun within(root: String, path: String): Boolean {
        val normalizedRoot = root.trimEnd('/')
        return path == normalizedRoot || path.startsWith("$normalizedRoot/")
    }

    fun selfRoots(): List<File> = listOfNotNull(
        context.cacheDir,
        File(context.filesDir, "logs"),
        File(context.filesDir, "tmp"),
        context.getExternalFilesDir(null),
    )
}
