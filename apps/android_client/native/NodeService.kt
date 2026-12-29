package org.localaicluster.worker

import android.app.*
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.os.*
import android.os.Process

internal const val CHANNEL = "lac_usb_worker"
internal const val NOTIFICATION = 7052
internal const val STOP = "org.localaicluster.worker.STOP"
internal const val CONTINUOUS = "continuous"
internal const val STARTED_AT = "elapsedStart"
internal const val THREADS = "threads"
internal const val BUDGET = "softBudgetMiB"

internal class Headroom {
    private var nextRead = 0L
    private var last: Float? = null
    fun read(context: Context): Float? {
        if (Build.VERSION.SDK_INT < 36) return null
        val now = SystemClock.elapsedRealtime()
        if (now >= nextRead) {
            try {
                val health = context.getSystemService(android.os.health.SystemHealthManager::class.java)
                nextRead = now + maxOf(1000L, health.cpuHeadroomMinIntervalMillis)
                last = health.getCpuHeadroom(null).takeIf { it in 0f..100f }
            } catch (_: RuntimeException) {
                last = null
                nextRead = now + 30000
            }
        }
        return last
    }
}

internal class Resources(context: Context, headroom: Float? = null) {
    private val memory = ActivityManager.MemoryInfo().also {
        context.getSystemService(ActivityManager::class.java).getMemoryInfo(it)
    }
    private val power = context.getSystemService(PowerManager::class.java)
    val thermal = power.currentThermalStatus
    val saver = power.isPowerSaveMode
    val plan = Budget(Runtime.getRuntime().availableProcessors(), (memory.totalMem shr 20).toInt(),
        (memory.availMem shr 20).toInt(), (memory.threshold shr 20).toInt(), thermal, saver, headroom)
    val blocked = memory.lowMemory || plan.blocked
}

internal fun canNotify(context: Context): Boolean {
    val manager = context.getSystemService(NotificationManager::class.java)
    manager.createNotificationChannel(NotificationChannel(
        CHANNEL, "USB CPU worker", NotificationManager.IMPORTANCE_LOW))
    val channel = manager.getNotificationChannel(CHANNEL)
    return manager.areNotificationsEnabled() && channel != null &&
        channel.importance >= NotificationManager.IMPORTANCE_LOW
}

internal fun powered(context: Context): Boolean {
    // Charging alone does not establish ADB connectivity.
    val info = context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
    return (info?.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) ?: 0) != 0
}

class NodeService : Service() {
    private external fun runCpu(threads: Int)
    private val main = Handler(Looper.getMainLooper())
    private var started = false

    override fun onBind(intent: Intent?) = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent == null || intent.action == STOP) {
            stopSelf()
            return START_NOT_STICKY
        }
        if (started) return START_NOT_STICKY
        val threads = intent.getIntExtra(THREADS, 0)
        val budget = intent.getIntExtra(BUDGET, 0)
        val snapshot = Resources(this)
        // Free memory can shift between UI submission and service creation.
        val count = minOf(threads, snapshot.plan.maxThreads)
        val limit = minOf(budget, snapshot.plan.limit)
        if (!snapshot.plan.accepts(count, limit) || !canNotify(this) ||
            snapshot.blocked || !powered(this)) {
            stopSelf()
            return START_NOT_STICKY
        }
        val continuous = intent.getBooleanExtra(CONTINUOUS, false)
        val duration = if (continuous) "持续运行" else "90 秒测试"
        started = true
        val open = PendingIntent.getActivity(this, 0,
            Intent(this, NodeActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val stop = PendingIntent.getService(this, 0,
            Intent(this, NodeService::class.java).setAction(STOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val notification = Notification.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.stat_sys_upload)
            .setContentTitle("LocalAICluster · CPU")
            .setContentText("$duration · CPU × $count · $limit MiB")
            .setContentIntent(open)
            .setUsesChronometer(true)
            .addExtras(Bundle().apply {
                for (key in listOf(LAN, WAN, JOINT)) putBoolean(key, intent.getBooleanExtra(key, false))
                putInt(THREADS, count)
                putInt(BUDGET, limit)
                putBoolean(CONTINUOUS, continuous)
                putLong(STARTED_AT, SystemClock.elapsedRealtime())
            })
            .setOngoing(true)
            .addAction(Notification.Action.Builder(null, "停止", stop).build())
            .build()
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(NOTIFICATION, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(NOTIFICATION, notification)
        }
        if (!continuous) main.postDelayed({ stopSelf() }, 90000L)
        main.post(object : Runnable {
            override fun run() {
                val pssMiB = Debug.getPss() / 1024
                if (Resources(this@NodeService).blocked || pssMiB >= limit ||
                    !canNotify(this@NodeService) || !powered(this@NodeService)) {
                    stopSelf()
                } else {
                    main.postDelayed(this, 1000)
                }
            }
        })
        Thread({
            try {
                System.loadLibrary("lac_worker")
                val pin = intent.getStringExtra(DESKTOP)
                if (pin != null) {
                    val peer = Peer(this, count, limit, pin, intent.getBooleanExtra(LAN, false),
                        intent.getBooleanExtra(WAN, false), intent.getBooleanExtra(JOINT, false))
                    Thread({ try { peer.serve() } finally { main.post { stopSelf() } } }, "lac-peer").start()
                }
                runCpu(count)
            } finally {
                main.post { stopSelf() }
            }
        }, "lac-usb-cpu").start()
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        main.removeCallbacksAndMessages(null)
        stopForeground(STOP_FOREGROUND_REMOVE)
        super.onDestroy()
        // RPC has no shutdown entry point. Never terminate the UI process.
        if (started && Application.getProcessName() == "$packageName:lac_worker") {
            Process.killProcess(Process.myPid())
        }
    }
}
