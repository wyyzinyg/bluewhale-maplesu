package com.maplesu.core.theme

import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

/** A catalog endpoint is independent of theme authorship, UI skin and download mode. */
data class ThemeStoreSource(val id: String, val url: String) {
    val urls: List<String> get() = when (this) {
        Maple -> listOf(url, MAPLE_BACKUP)
        Bluefish -> listOf(url, BLUEFISH_BACKUP)
        else -> listOf(url)
    }

    companion object {
        val Maple = ThemeStoreSource("maplesu", "https://fengqiufq.github.io/maplesu-theme-market/index.json")
        val Fina = ThemeStoreSource("finasu", "https://folk.mysqil.com/api/themes")
        // BluefishSU 自家主题商店：索引与主题包都在自家 CDN，不依赖任何上游服务。
        val Bluefish = ThemeStoreSource("bluefish", "https://bluewhale-release-bluewhale-update-d8e0r9wc21f00b8.webapps.tcloudbase.com/theme-market/index.json?v=3")
        const val BLUEFISH_BACKUP = "https://aka.doubaocdn.com/s/Q3CaI9osCh"
        const val MAPLE_BACKUP = "https://raw.githubusercontent.com/FengQiuFQ/maplesu-theme-market/main/index.json"
        const val PREFERENCE = "theme_store_source"
        const val CUSTOM_URL = "theme_store_custom_url"

        fun custom(value: String): ThemeStoreSource {
            val url = requireNotNull(value.trim().toHttpUrlOrNull()) { "Invalid theme index URL" }
            require(url.isHttps && url.username.isEmpty() && url.password.isEmpty() && url.fragment == null) {
                "Use an HTTPS theme index URL without credentials or a fragment"
            }
            return ThemeStoreSource("custom", url.toString())
        }

        internal fun resolve(id: String?, customUrl: String): ThemeStoreSource = when (id) {
            Bluefish.id -> Bluefish
            Maple.id -> Maple
            "custom" -> custom(customUrl)
            // 首次进入（PREFERENCE 为空）走自家商店；上游商店仍可手动切换。
            else -> Bluefish
        }
    }
}
