package dev.maplesu.manager.identity

/**
 * 仅用于迁移/旧数据清理/旧授权表识别，绝不用于新安装身份。
 * 新包名是 [BluefishIdentity.PACKAGE_NAME]；本对象不参与 BuildConfig / Manifest / KSU 认主。
 */
object LegacyIdentity {
    const val PACKAGE_NAME = "com.blue.whale.mask"
    const val MANAGER_PACKAGE = "com.blue.whale.mask"
    const val BACKUP_DIR = "Download/BluefishSU/backup"
    const val CERT_SHA256 = "863878da8763d51c8316a81bdec40b6f9fdee236ff00db987e09d4a3f0434581"
}
