package com.maplesu.core.ui.screen.settings

import android.os.Build
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringArrayResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.maplesu.core.R
import com.maplesu.core.data.repository.SettingsRepositoryImpl
import com.maplesu.core.theme.ThemeHomeLayout
import com.maplesu.core.ui.LocalUiMode
import com.maplesu.core.ui.UiMode
import com.maplesu.core.ui.component.material.SegmentedColumn
import com.maplesu.core.ui.screen.home.rememberThemeHomeLayout
import com.maplesu.core.ui.util.WallpaperPrefs

/** One set of entries and preference ownership, presented by each skin's native controls. */
@Composable
internal fun AppearanceSettingsBody(uiState: SettingsUiState, actions: SettingsScreenActions) {
    val operations = LocalThemeOperations.current
    val revision = WallpaperPrefs.observe()
    val repo = remember { SettingsRepositoryImpl() }
    // Refresh controls after a theme/reset or an edit on another appearance page.
    key(revision) {
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            AppearanceGroup(stringResource(R.string.theme_section_theme), listOf {
                ThemeRow(stringResource(R.string.theme_store),stringResource(R.string.theme_appearance_store_summary),
                    Icons.Rounded.Storefront,onClick=actions.onOpenThemeStore)
            })
            AppearanceGroup(stringResource(R.string.theme_section_design), listOf(
                { ThemeDropdown(stringResource(R.string.settings_ui_mode),UiMode.entries.map { it.name },
                    if (uiState.uiMode == UiMode.Material.value) 1 else 0,actions.onSetUiModeIndex) },
                { ThemeRow(stringResource(R.string.settings_theme),stringResource(R.string.settings_theme_summary),
                    Icons.Rounded.Palette,onClick=actions.onOpenTheme) },
                { ThemeSlider(stringResource(R.string.settings_page_scale),repo.pageScale,.8f..1.1f) { repo.pageScale=it } },
            ))
            AppearanceGroup(stringResource(R.string.theme_section_home), listOf(
                { ThemeSwitch(stringResource(R.string.settings_navigation_badge),repo.enableNavigationBadge,
                    summary=stringResource(R.string.settings_navigation_badge_summary)) { repo.enableNavigationBadge=it } },
                { ThemeDropdown(stringResource(R.string.settings_module_description_max_lines),
                    (1..5).map { "$it ${stringResource(R.string.unit_lines)}" },repo.moduleDescriptionMaxLines.coerceIn(1,5)-1) {
                    repo.moduleDescriptionMaxLines=it+1
                } },
            ))
            AppearanceGroup(stringResource(R.string.theme_section_images), listOf(
                { ThemeRow(stringResource(R.string.theme_wallpaper),stringResource(R.string.theme_appearance_wallpaper_summary),
                    Icons.Rounded.Wallpaper,onClick=actions.onOpenWallpaper) },
            ))
            AppearanceGroup(stringResource(R.string.theme_section_navigation), buildList {
                if (LocalUiMode.current == UiMode.Miuix) {
                    if (Build.VERSION.SDK_INT >= 33) add {
                        ThemeSwitch(stringResource(R.string.settings_enable_blur),repo.enableBlur,
                            summary=stringResource(R.string.settings_enable_blur_summary)) { repo.enableBlur=it }
                    }
                    add { ThemeSwitch(stringResource(R.string.settings_floating_bottom_bar),repo.enableFloatingBottomBar,
                        summary=stringResource(R.string.settings_floating_bottom_bar_summary)) { repo.enableFloatingBottomBar=it } }
                    if (repo.enableFloatingBottomBar && Build.VERSION.SDK_INT >= 33) add {
                        ThemeSwitch(stringResource(R.string.settings_enable_glass),repo.enableFloatingBottomBarBlur,
                            summary=stringResource(R.string.settings_enable_glass_summary)) { repo.enableFloatingBottomBarBlur=it }
                    }
                }
                if (Build.VERSION.SDK_INT >= 34) add {
                    ThemeSwitch(stringResource(R.string.settings_enable_predictive_back),repo.enablePredictiveBack,
                        summary=stringResource(R.string.settings_enable_predictive_back_summary)) { repo.enablePredictiveBack=it }
                }
                add { ThemeSwitch(stringResource(R.string.settings_enable_swipe_dismiss),repo.enableSwipeDismiss,
                    summary=stringResource(R.string.settings_enable_swipe_dismiss_summary)) { repo.enableSwipeDismiss=it } }
                add { ThemeDropdown(stringResource(R.string.settings_pager_gesture_mode),listOf(
                    stringResource(R.string.settings_pager_gesture_native),stringResource(R.string.settings_pager_gesture_cross_axis),
                    stringResource(R.string.settings_pager_gesture_ios_like)),repo.pagerInterceptionMode.coerceIn(0,2)) { repo.pagerInterceptionMode=it } }
            })
            AppearanceGroup("",listOf { ThemeResetPreference(operations::reset) })
        }
    }
}

@Composable
private fun AppearanceGroup(title: String, rows: List<@Composable () -> Unit>) {
    Column(verticalArrangement=Arrangement.spacedBy(8.dp)) {
        if (title.isNotEmpty()) ThemeText(title,Modifier.padding(start=8.dp,top=8.dp),secondary=true)
        when (LocalUiMode.current) {
            UiMode.Miuix -> top.yukonga.miuix.kmp.basic.Card(Modifier.fillMaxWidth()) { rows.forEach { it() } }
            UiMode.Material -> SegmentedColumn(Modifier.fillMaxWidth(),content=rows)
        }
    }
}

