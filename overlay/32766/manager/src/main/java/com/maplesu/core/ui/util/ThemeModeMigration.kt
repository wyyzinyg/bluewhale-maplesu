package com.maplesu.core.ui.util

import android.content.Context

/**
 * 32766 一次性迁移：升级到 4.1.2-ly 后把配色模式统一为「跟随系统」。
 *
 * 只在第一次启动生效；用户之后手动选择浅色/深色不会被再次覆盖。
 */
object ThemeModeMigration {
    private const val MIGRATED = "theme_mode_migrated_32766"

    fun ensure(context: Context) {
        val prefs = AppearancePreferences.prefs(context)
        if (prefs.getBoolean(MIGRATED, false)) return
        prefs.edit()
            .putInt("color_mode", 0)
            .putBoolean(MIGRATED, true)
            .apply()
    }
}
