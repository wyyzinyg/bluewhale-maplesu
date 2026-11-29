package com.maplesu.core.theme

/** 32766 起只展示这 5 套自营主题；旧包仍保留在用户本地，不强制删除。 */
object ThemeCatalog {
    val allowedIds = setOf("blue-depth", "moonlight", "aurora", "coral", "ink")

    fun filter(entries: List<StoreTheme>): List<StoreTheme> =
        entries.filter { it.id in allowedIds }.distinctBy { it.id }
}
