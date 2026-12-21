package app.zolgo.android

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

/** Общий разборщик JSON: лишние поля и null из bridge.js не мешают. */
val J = Json { ignoreUnknownKeys = true; explicitNulls = false; coerceInputValues = true }

@Serializable
data class Coordinate(val lat: Double, val lon: Double)

@Serializable
data class DataInfo(val demo: Boolean, val updated: String, val chains: List<String> = emptyList(), val nItems: Int, val nStores: Int)

/** Товар из поиска (q — размер упаковки, min — самая низкая цена среди магазинов). */
@Serializable
data class Product(
    val b: String,
    val n: String,
    val q: String = "",
    val min: Double = 0.0,
    val t: String? = null,      // название на языке интерфейса
    val i: String? = null,      // значок категории
    val img: String? = null,    // фото (Open Food Facts)
    val sim: Boolean? = null,   // фото похожего товара, а не этого
)

@Serializable
data class CartLine(
    val code: String,
    val name: String,
    val size: String,
    val query: String,
    val anyBrand: Boolean = true,
    val qty: Int = 1,
    val tr: String? = null,
    val icon: String? = null,
    val img: String? = null,
    val sim: Boolean? = null,
)

@Suppress("EnumEntryName")
@Serializable
enum class Car { petrol, hybrid, ev }

/** timeValue: 0 — низкая, 1 — средняя, 2 — высокая ценность времени. */
@Serializable
data class TripSettings(val radiusKm: Double = 7.0, val car: Car = Car.petrol, val timeValue: Int = 1)

// результат расчёта (то, что отдаёт bridge.js)

@Serializable
data class PlanLine(
    val key: String,
    val name: String,
    val t: String? = null,
    val i: String? = null,
    val img: String? = null,
    val sim: Boolean? = null,
    val size: String = "",
    val price: Double,
    val qty: Int,
    val cost: Double,
)

@Serializable
data class PlanStore(
    val id: String,
    val name: String,
    val chain: String = "",
    val city: String = "",
    val address: String = "",
    val lat: Double,
    val lon: Double,
    val approx: Boolean = false,
    val km: Double,
    val min: Double,
    val sum: Double,
    val lines: List<PlanLine>,
) {
    /** Подпись под названием: сеть и город (город не повторяем, если он уже в названии). */
    val subtitle: String
        get() = listOf(chain, if (name.contains(city)) "" else city).filter { it.isNotEmpty() }.joinToString(" · ")
}

@Serializable
data class Plan(
    val basket: Double,
    val travel: Double,
    val km: Double,
    val min: Double,
    val total: Double,
    val missing: List<String> = emptyList(),
    val stores: List<PlanStore> = emptyList(),
)

@Serializable
data class SolveResult(
    val empty: Boolean,
    val rec: Plan? = null,
    val alt: Plan? = null,
    val savings: Double? = null,
    val altLacks: Int = 0,
)

@Serializable
data class Language(val id: String, val n: String, val rtl: Boolean = false)

@Serializable
data class City(val id: String, val lat: Double, val lon: Double, val n: Map<String, String>) {
    fun name(lang: String) = n[lang] ?: n["en"] ?: id
}

// оглавление цен на GitHub Pages

@Serializable
data class TrFile(val file: String, val n: Int, val bytes: Int? = null) {
    /** Метка версии файла: меняется, когда файл пересобран с другим содержимым. */
    fun stamp(updated: String) = "$updated|$n|${bytes ?: 0}"
}

@Serializable
data class RegionInfo(
    val id: String,
    val n: Map<String, String>,
    val lat: Double,
    val lon: Double,
    val radiusKm: Double,
    val file: String,
    val stores: Int = 0,
    val items: Int = 0,
    val tr: Map<String, TrFile>? = null,
    val img: TrFile? = null,
) {
    fun name(lang: String) = n[lang] ?: n["en"] ?: id
}

@Serializable
data class PriceIndex(val version: Int = 1, val updated: String, val regions: List<RegionInfo>)
