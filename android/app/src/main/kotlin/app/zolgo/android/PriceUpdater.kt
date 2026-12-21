package app.zolgo.android

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import java.io.IOException
import java.io.RandomAccessFile
import java.util.concurrent.TimeUnit
import kotlin.math.asin
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

/** Адрес, где GitHub Actions публикует цены (GitHub Pages). */
object PriceConfig {
    const val BASE = "https://vatnka.github.io/zolgo/"
}

/** Скачивает оглавление и файлы нужного региона, хранит их в files/regions/. */
class PriceUpdater(ctx: Context) {
    private val dir = File(ctx.filesDir, "regions")
    private val http = OkHttpClient.Builder()
        .connectTimeout(30, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .build()

    fun cachedFile(region: String) = File(dir, "$region.json")
    fun cachedTr(region: String, lang: String) = File(dir, "$region.$lang.json")
    fun cachedImg(region: String) = File(dir, "$region.img.json")

    suspend fun fetchIndex(): PriceIndex = withContext(Dispatchers.IO) {
        http.newCall(Request.Builder().url(PriceConfig.BASE + "index.json").build()).execute().use { r ->
            if (!r.isSuccessful) throw IOException("HTTP ${r.code}")
            J.decodeFromString<PriceIndex>(r.body.string())
        }
    }

    suspend fun download(region: RegionInfo): File = save(region.file, cachedFile(region.id))

    suspend fun downloadTr(tr: TrFile, region: String, lang: String): File =
        save(tr.file, if (lang == "img") cachedImg(region) else cachedTr(region, lang))

    /** Скачивает файл во временный и, если это целый JSON-объект, атомарно кладёт на место. */
    private suspend fun save(path: String, dest: File): File = withContext(Dispatchers.IO) {
        dir.mkdirs()
        val tmp = File(dir, dest.name + ".part")
        http.newCall(Request.Builder().url(PriceConfig.BASE + path).build()).execute().use { r ->
            if (!r.isSuccessful) throw IOException("HTTP ${r.code}")
            tmp.outputStream().use { out -> r.body.byteStream().copyTo(out) }
        }
        if (!looksLikeJson(tmp)) { tmp.delete(); throw IOException("битый файл $path") }   // битый файл в кэш не кладём
        if (!tmp.renameTo(dest)) { tmp.delete(); throw IOException("не удалось сохранить $path") }
        dest
    }

    private fun looksLikeJson(f: File): Boolean {
        if (f.length() < 2) return false
        RandomAccessFile(f, "r").use { raf ->
            fun firstNonSpace(from: Long, step: Int): Int {
                var p = from
                while (p in 0 until raf.length()) {
                    raf.seek(p); val c = raf.read()
                    if (c != ' '.code && c != '\n'.code && c != '\r'.code && c != '\t'.code) return c
                    p += step
                }
                return -1
            }
            return firstNonSpace(0, 1) == '{'.code && firstNonSpace(raf.length() - 1, -1) == '}'.code
        }
    }

    companion object {
        /** Регион для точки: выбранный город с тем же id, иначе ближайший центр региона. */
        fun region(home: Coordinate, cityId: String?, regions: List<RegionInfo>): RegionInfo? {
            if (cityId != null) regions.firstOrNull { it.id == cityId }?.let { return it }
            return regions.minByOrNull { dist(it, home) - it.radiusKm }
        }

        fun dist(r: RegionInfo, c: Coordinate): Double {
            val t = Math.PI / 180
            val dLat = (c.lat - r.lat) * t
            val dLon = (c.lon - r.lon) * t
            val x = sin(dLat / 2) * sin(dLat / 2) + cos(r.lat * t) * cos(c.lat * t) * sin(dLon / 2) * sin(dLon / 2)
            return 2 * 6371 * asin(sqrt(x))
        }
    }
}
