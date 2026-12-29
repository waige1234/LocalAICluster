package org.localaicluster.worker

// Pure Kotlin checks, no device or emulator needed.
fun main() {
    val cool = Budget(8, 12288, 8350, 512, 0, false, 89f)
    check(cool.threads == 7 && cool.limit == 6784 && cool.maxThreads == 8)
    check(cool.accepts(8, 2048) && !cool.accepts(9, 2048))
    check(!cool.accepts(8, cool.limit + 1))
    check(Budget(8, 8192, 4000, 800, 0, false, 25f).threads == 2)
    check(Budget(8, 8192, 4000, 800, 0, false, null).threads == 2)
    check(Budget(8, 8192, 4000, 800, 1, false, 98f).threads == 4)
    check(Budget(8, 8192, 4000, 800, 0, true, 98f).maxThreads == 4)
    check(Budget(1, 2048, 1900, 400, 0, false, 0f).threads == 1)
    check(Budget(8, 8192, 4000, 800, 2, false, null).blocked)
    check(Budget(8, 8192, 1500, 900, 0, false, null).blocked)
    println("Android CPU, fallback, memory, thermal and power checks passed")
}
