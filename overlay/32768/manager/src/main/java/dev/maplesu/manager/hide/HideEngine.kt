package dev.maplesu.manager.hide

import java.io.File
import java.util.UUID

/** 单模式下的能力层级；只由 BluefishSU 自身实际获得的 root 能力决定。 */
enum class HideLevel {
    A0, A1, A2;

    companion object {
        fun from(root: RootCapability): HideLevel = when {
            root.kernelToken -> A2
            root.runtimeRoot -> A1
            else -> A0
        }
    }
}

/** root 来源探测结果；不把“装了管理器”误判成有 root。 */
data class RootCapability(
    val runtimeRoot: Boolean,
    val kernelToken: Boolean,
    val source: String,
    val unavailableReason: String = "",
)

enum class PathKind {
    SELF_CACHE, SELF_LOG, SELF_APK, SELF_TMP, SELF_EXPORT,
    THIRD_PARTY, ROOT_BACKEND, SYSTEM, UNKNOWN,
}

data class PathEntry(
    val path: String,
    val owner: String,
    val kind: PathKind,
    val minLevel: HideLevel,
    val note: String = "",
)

data class AuditItem(
    val path: String,
    val exists: Boolean,
    val registered: Boolean,
    val protected: Boolean,
    val suggestedKind: PathKind,
    val suggestedLevel: HideLevel,
)

data class DeletePlan(
    val entry: PathEntry,
    val allowed: Boolean,
    val reason: String,
)

/**
 * 只删登记过的自有文件。未登记的文件只审计，不进入删除队列；
 * 这是“不靠藏，靠生命周期”的底线。
 */
class PathLedger(
    private val file: File,
    private val allowedOwner: String = "com.bluefish.ultra",
) {
    private val entries = linkedMapOf<String, PathEntry>()

    init {
        load()
        file.parentFile?.mkdirs()
    }

    @Synchronized
    fun record(entry: PathEntry): Boolean {
        val normalized = normalize(entry.path)
        if (normalized.isEmpty()) return false
        if (entry.owner != allowedOwner) return false
        if (entries.containsKey(normalized)) return false
        entries[normalized] = entry.copy(path = normalized)
        save()
        return true
    }

    @Synchronized
    fun forget(path: String): Boolean {
        val removed = entries.remove(normalize(path)) != null
        if (removed) save()
        return removed
    }

    @Synchronized
    fun contains(path: String): Boolean = entries.containsKey(normalize(path))

    @Synchronized
    fun all(): List<PathEntry> = entries.values.toList()

    private fun load() {
        if (!file.isFile) return
        file.readLines(Charsets.UTF_8).forEach { line ->
            if (line.isBlank() || line.startsWith("#")) return@forEach
            val parts = line.split('\t')
            if (parts.size < 4) return@forEach
            val kind = runCatching { PathKind.valueOf(parts[2]) }.getOrElse { PathKind.UNKNOWN }
            val level = runCatching { HideLevel.valueOf(parts[3]) }.getOrElse { HideLevel.A0 }
            entries[normalize(parts[0])] = PathEntry(parts[0], parts[1], kind, level, parts.getOrElse(4) { "" })
        }
    }

    private fun save() {
        val temp = File(file.parentFile ?: File("."), "${file.name}.part")
        temp.writeText(buildString {
            appendLine("# BluefishSU Ultra PathLedger v1")
            entries.values.forEach { e ->
                append(e.path.replace('\t', ' ')).append('\t')
                append(e.owner.replace('\t', ' ')).append('\t')
                append(e.kind.name).append('\t')
                append(e.minLevel.name).append('\t')
                appendLine(e.note.replace('\t', ' '))
            }
        }, Charsets.UTF_8)
        if (file.exists() && !file.delete()) return
        temp.renameTo(file)
    }

    private fun normalize(path: String): String = path.trim().trimEnd('/')
}

/** 硬阻断目录：任何层级都不允许删除。 */
object SensitiveGuard {
    private val protectedPrefixes = listOf(
        "/data/adb", "/data/property", "/data/system", "/data/misc", "/metadata",
        "/apex", "/system", "/vendor", "/odm", "/product", "/boot", "/proc", "/sys",
        "/data/vendor", "/data/tombstones",
    )

    fun isProtected(path: String): Boolean {
        val p = runCatching { java.nio.file.Paths.get(path.trim()).normalize().toString() }
            .getOrDefault(path.trim())
            .trimEnd('/')
        if (!p.startsWith("/")) return true
        if (protectedPrefixes.any { p == it || p.startsWith("$it/") }) return true
        // 其他 App 的私有目录一律不碰；只允许 BluefishSU 自己的目录。
        // 必须按“完整包名 + /”判断，不能用 startsWith(包名)，
        // 否则 /data/data/com.bluefish.ultra.evil 会被误放行。
        if (p.startsWith("/data/data/")) {
            val pkg = p.removePrefix("/data/data/").substringBefore('/')
            return pkg != OWN_PACKAGE
        }
        if (p.startsWith("/data/user/")) {
            val tail = p.removePrefix("/data/user/")
            if ('/' !in tail) return true
            val pkg = tail.substringAfter('/').substringBefore('/')
            return pkg != OWN_PACKAGE
        }
        if (p.startsWith("/data/user_de/")) {
            val tail = p.removePrefix("/data/user_de/")
            if ('/' !in tail) return true
            val pkg = tail.substringAfter('/').substringBefore('/')
            return pkg != OWN_PACKAGE
        }
        return false
    }

    private const val OWN_PACKAGE = "com.bluefish.ultra"
}

class PathAudit(private val ledger: PathLedger) {
    /**
     * 只读审计。扫描范围由调用方给出；默认由 A0 传入自身 cache/files，
     * A1 才允许加入自有临时目录。返回未登记项，不自动删除。
     */
    fun audit(roots: List<File>, maxEntries: Int = 2000): List<AuditItem> {
        val out = ArrayList<AuditItem>()
        for (root in roots) {
            if (!root.exists()) continue
            root.walkTopDown().onEnter { out.size < maxEntries }.forEach { f ->
                if (out.size >= maxEntries) return@forEach
                val path = f.absolutePath
                if (f == root) return@forEach
                val registered = ledger.contains(path)
                val protected = SensitiveGuard.isProtected(path)
                out += AuditItem(
                    path = path,
                    exists = true,
                    registered = registered,
                    protected = protected,
                    suggestedKind = when {
                        protected -> PathKind.SYSTEM
                        path.contains("/cache/") || path.contains("/code_cache/") -> PathKind.SELF_CACHE
                        path.endsWith(".log") -> PathKind.SELF_LOG
                        path.endsWith(".apk") -> PathKind.SELF_APK
                        path.startsWith("/data/local/tmp/") -> PathKind.SELF_TMP
                        else -> PathKind.UNKNOWN
                    },
                    suggestedLevel = if (protected) HideLevel.A2 else HideLevel.A0,
                )
            }
        }
        return out
    }
}

class DeleteEngine(
    private val trashDir: File,
    private val ledger: PathLedger,
    private val retentionDays: Int = 3,
) {
    init {
        trashDir.mkdirs()
    }

    fun preview(entries: List<PathEntry>, level: HideLevel): List<DeletePlan> = entries.map { entry ->
        val path = File(entry.path)
        val canonical = runCatching { path.canonicalPath }.getOrNull()
        when {
            SensitiveGuard.isProtected(entry.path) ->
                DeletePlan(entry, false, "受保护路径")
            canonical != null && SensitiveGuard.isProtected(canonical) ->
                DeletePlan(entry, false, "受保护路径（符号链接解析后）")
            !ledger.contains(entry.path) ->
                DeletePlan(entry, false, "未登记，只审计")
            entry.minLevel.ordinal > level.ordinal ->
                DeletePlan(entry, false, "当前层级不足")
            !path.exists() ->
                DeletePlan(entry, false, "文件已不存在")
            else -> DeletePlan(entry, true, "可移入 3 天隔离区")
        }
    }

    /** 只接受 preview 判定为 allowed 的条目；移动失败不改动源。 */
    fun moveToTrash(entries: List<DeletePlan>): Int {
        var moved = 0
        for (plan in entries) {
            if (!plan.allowed) continue
            val src = File(plan.entry.path)
            if (!src.exists()) continue
            val canonical = runCatching { src.canonicalPath }.getOrNull() ?: continue
            if (SensitiveGuard.isProtected(canonical)) continue
            val target = File(trashDir, "${System.currentTimeMillis()}-${UUID.randomUUID()}-${src.name}")
            val origin = originFile(target.name)
            val ok = runCatching {
                if (src.isDirectory) src.copyRecursively(target, overwrite = false)
                else src.copyTo(target, overwrite = false)
                origin.writeText(src.absolutePath, Charsets.UTF_8)
                val removed = if (src.isDirectory) src.deleteRecursively() else src.delete()
                removed && target.exists()
            }.getOrDefault(false)
            if (ok) {
                ledger.forget(plan.entry.path)
                moved++
            } else {
                runCatching { if (target.isDirectory) target.deleteRecursively() else target.delete() }
                runCatching { origin.delete() }
            }
        }
        return moved
    }

    fun restore(trashName: String): Boolean {
        if (File(trashName).name != trashName) return false
        val src = File(trashDir, trashName)
        if (!src.exists() || src.name.endsWith(ORIGIN_SUFFIX)) return false
        val origin = originFile(trashName)
        val originalPath = runCatching { origin.readText(Charsets.UTF_8).trim() }.getOrNull()
        if (originalPath.isNullOrBlank()) return false
        if (SensitiveGuard.isProtected(originalPath)) return false
        val dest = File(originalPath)
        if (dest.exists()) return false
        val parent = dest.parentFile ?: return false
        if (!parent.exists() && !parent.mkdirs()) return false
        return runCatching {
            if (src.isDirectory) src.copyRecursively(dest, overwrite = false)
            else src.copyTo(dest, overwrite = false)
            val removed = if (src.isDirectory) src.deleteRecursively() else src.delete()
            removed && dest.exists() && origin.delete()
        }.getOrDefault(false)
    }

    fun purgeExpired(nowMillis: Long = System.currentTimeMillis(), retention: Int = retentionDays): Int {
        val cutoff = nowMillis - retention.toLong() * 24L * 60L * 60L * 1000L
        var removed = 0
        trashDir.listFiles()?.forEach { f ->
            if (f.name.endsWith(ORIGIN_SUFFIX)) return@forEach
            if (f.lastModified() < cutoff) {
                val origin = originFile(f.name)
                if (runCatching { if (f.isDirectory) f.deleteRecursively() else f.delete() }.getOrDefault(false)) {
                    runCatching { origin.delete() }
                    removed++
                }
            }
        }
        // 清理已经失去对应隔离项的孤儿 origin 文件。
        trashDir.listFiles()?.forEach { f ->
            if (!f.name.endsWith(ORIGIN_SUFFIX)) return@forEach
            val payload = File(trashDir, f.name.removeSuffix(ORIGIN_SUFFIX))
            if (!payload.exists() && f.lastModified() < cutoff) runCatching { f.delete() }
        }
        return removed
    }

    fun trashEntries(): List<File> = trashDir.listFiles()
        ?.filterNot { it.name.endsWith(ORIGIN_SUFFIX) }
        ?.sortedByDescending { it.lastModified() }
        .orEmpty()

    private fun originFile(trashName: String): File = File(trashDir, "$trashName$ORIGIN_SUFFIX")

    private companion object {
        const val ORIGIN_SUFFIX = ".origin"
    }
}

/**
 * 单模式隐藏引擎：A0 只清自身缓存/导出，A1 加自有 tmp/log/旧 APK，
 * A2 只做管理器 app-private 数据清理与只读审计；永远不碰 root 后端。
 */
class HideEngine(
    private val ledger: PathLedger,
    private val audit: PathAudit,
    private val deleter: DeleteEngine,
) {
    fun level(root: RootCapability): HideLevel = HideLevel.from(root)

    fun canDelete(entry: PathEntry, level: HideLevel): Boolean =
        entry.minLevel.ordinal <= level.ordinal && !SensitiveGuard.isProtected(entry.path) && ledger.contains(entry.path)

    fun audit(roots: List<File>): List<AuditItem> = audit.audit(roots)

    fun preview(entries: List<PathEntry>, level: HideLevel): List<DeletePlan> = deleter.preview(entries, level)

    fun clean(entries: List<PathEntry>, level: HideLevel): Int = deleter.moveToTrash(preview(entries, level))

    fun purgeExpired(nowMillis: Long = System.currentTimeMillis()): Int = deleter.purgeExpired(nowMillis)

    /** 能力文案只读展示，不提供用户隐藏开关。 */
    fun statusText(root: RootCapability): String {
        val level = level(root)
        return when (level) {
            HideLevel.A2 -> "A2 · 内核层（per-UID 视图，不落 su）"
            HideLevel.A1 -> "A1 · 运行时（只清自身痕迹）"
            HideLevel.A0 -> "A0 · 应用层（未获得 root 或未授权）" +
                if (root.unavailableReason.isBlank()) "" else " · ${root.unavailableReason}"
        }
    }
}
