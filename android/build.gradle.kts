plugins {
    id("com.android.application") version "9.5.3" apply false
    id("org.jetbrains.kotlin.plugin.compose") version "2.5.0" apply false
    id("org.jetbrains.kotlin.plugin.serialization") version "2.5.0" apply false
}

// Сборка — вне Documents (iCloud дублирует файлы « 2» и ломает dex) — на внешнем диске, рядом с SDK.
val outside = file("/Volumes/Samsung 2/Android/build")
if (outside.parentFile.isDirectory) {
    allprojects { layout.buildDirectory.set(outside.resolve(path.replace(":", "_").ifEmpty { "root" })) }
}
