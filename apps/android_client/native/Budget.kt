package org.localaicluster.worker

// One policy shared by the UI and service. The worker's own PSS is a soft limit.
internal class Budget(val cores: Int, val total: Int, val free: Int, threshold: Int,
                      heat: Int, saver: Boolean, val headroom: Float?) {
    val reserve = maxOf(1024, total / 8, threshold + 512)
    val limit = ((free - reserve).coerceAtLeast(0) / 128) * 128
    val maxThreads = if (heat > 0 || saver) maxOf(1, cores / 2) else cores
    private val available = headroom?.takeIf { it in 0f..100f }?.let {
        (cores * it / 100f).toInt()
    } ?: minOf(2, maxOf(1, cores / 2))
    val threads = available.coerceIn(1, minOf(maxThreads, maxOf(1, cores - 1)))
    val blocked = limit < 256 || heat >= 2
    fun accepts(count: Int, memory: Int) =
        !blocked && count in 1..maxThreads && memory in 256..limit
}
