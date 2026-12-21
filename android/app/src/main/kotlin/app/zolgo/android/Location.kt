package app.zolgo.android

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.location.LocationRequest
import android.os.Build
import android.os.CancellationSignal
import android.os.Looper
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeoutOrNull
import kotlin.coroutines.resume

fun hasLocationPermission(ctx: Context) =
    listOf(Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION)
        .any { ctx.checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }

/** Однократное определение местоположения (без сервисов Google). null — нет разрешения или не удалось. */
@SuppressLint("MissingPermission")
suspend fun currentLocation(ctx: Context): Location? {
    if (!hasLocationPermission(ctx)) return null
    val lm = ctx.getSystemService(LocationManager::class.java) ?: return null
    val candidates = buildList {
        if (Build.VERSION.SDK_INT >= 31) add(LocationManager.FUSED_PROVIDER)
        add(LocationManager.NETWORK_PROVIDER)
        add(LocationManager.GPS_PROVIDER)
    }
    val provider = candidates.firstOrNull { runCatching { lm.isProviderEnabled(it) }.getOrDefault(false) }
    val fresh = provider?.let { p ->
        withTimeoutOrNull(15_000) {
            suspendCancellableCoroutine<Location?> { cont ->
                if (Build.VERSION.SDK_INT >= 31) {
                    // высокая точность: подключает и GPS, а не только Wi-Fi/вышки — иначе на улице часто «не удалось»
                    val cancel = CancellationSignal()
                    cont.invokeOnCancellation { cancel.cancel() }
                    val req = LocationRequest.Builder(0L).setQuality(LocationRequest.QUALITY_HIGH_ACCURACY)
                        .setDurationMillis(15_000).build()
                    lm.getCurrentLocation(p, req, cancel, ctx.mainExecutor) { cont.resume(it) }
                } else if (Build.VERSION.SDK_INT >= 30) {
                    val cancel = CancellationSignal()
                    cont.invokeOnCancellation { cancel.cancel() }
                    lm.getCurrentLocation(p, cancel, ctx.mainExecutor) { cont.resume(it) }
                } else {
                    val l = object : LocationListener {
                        override fun onLocationChanged(loc: Location) {
                            if (cont.isActive) cont.resume(loc)
                        }
                    }
                    cont.invokeOnCancellation { lm.removeUpdates(l) }
                    @Suppress("DEPRECATION")
                    lm.requestSingleUpdate(p, l, Looper.getMainLooper())
                }
            }
        }
    }
    return fresh ?: candidates.firstNotNullOfOrNull { runCatching { lm.getLastKnownLocation(it) }.getOrNull() }
}
