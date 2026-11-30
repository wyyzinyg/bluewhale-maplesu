package com.maplesu.core.ui.util

import android.content.Context
import org.json.JSONObject

/**
 * 32767：主题商店只剩 5 套授权主题。正在使用已下架主题的设备需要明确回落，
 * 避免主题运行时继续引用已不存在的 style/asset 目录。
 */
object RetiredThemeMigration {
    private const val MIGRATED = "theme_retired_fallback_32767"
    private val RETIRED = listOf("夜潮", "松石", "琥珀", "樱白", "蓝焰")

    fun ensure(context: Context): String? {
        val prefs = AppearancePreferences.prefs(context)
        if (prefs.getBoolean(MIGRATED, false)) return null
        val raw = prefs.getString("theme_document", null)
        val name = runCatching { JSONObject(raw ?: "{}").optString("meta_name") }.getOrDefault("")
        if (name.isBlank() || RETIRED.none { name.contains(it) }) {
            prefs.edit().putBoolean(MIGRATED, true).apply()
            return null
        }
        val editor = prefs.edit()
            .remove("theme_document")
            .remove("theme_generation")
            .remove("theme_modified")
        prefs.all.keys.filter { it.startsWith("theme_nav_override_") }.forEach { editor.remove(it) }
        editor.putBoolean(MIGRATED, true).commit()
        return name
    }
}
