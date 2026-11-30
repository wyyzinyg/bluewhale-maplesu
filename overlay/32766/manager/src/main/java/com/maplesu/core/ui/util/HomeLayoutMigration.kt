package com.maplesu.core.ui.util

import android.content.Context

/**
 * 32767：旧版本把用户停在「大卡片」，导致默认三卡片升级后仍是单张大卡。
 * 这里只做一次迁移，用户之后手动选择的布局不会再被覆盖。
 */
object HomeLayoutMigration {
    private const val MIGRATED = "home_layout_migrated_32767"
    private const val LAYOUT_KEY = "home_card_layout"

    fun ensure(context: Context) {
        val prefs = AppearancePreferences.prefs(context)
        if (prefs.getBoolean(MIGRATED, false)) return
        val stored = prefs.getString(LAYOUT_KEY, null)
        val editor = prefs.edit().putBoolean(MIGRATED, true)
        if (stored == null || stored == "large") editor.putString(LAYOUT_KEY, "three")
        editor.apply()
    }
}
