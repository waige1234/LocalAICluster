package org.localaicluster.worker

import android.Manifest
import android.app.*
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.*
import android.widget.*

class NodeActivity : Activity() {
    private val handler = Handler(Looper.getMainLooper())
    private lateinit var state: TextView
    private lateinit var start: Button
    private lateinit var stop: Button
    private lateinit var threads: SeekBar
    private lateinit var budget: SeekBar
    private val teal = Color.rgb(12, 106, 91)
    private val ink = Color.rgb(22, 42, 48)
    private fun dp(px: Int) = (px * resources.displayMetrics.density).toInt()
    private fun style(fill: Int) = GradientDrawable().apply {
        setColor(fill)
        cornerRadius = dp(14).toFloat()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val scroll = ScrollView(this).apply {
            setBackgroundColor(Color.rgb(242, 247, 246))
            fitsSystemWindows = true
        }
        val column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(24), dp(32), dp(24), dp(32))
        }
        scroll.addView(column)
        fun label(value: String, size: Int = 15, strong: Boolean = false): TextView {
            return TextView(this).apply {
                text = value
                textSize = size.toFloat()
                setTextColor(ink)
                if (strong) setTypeface(typeface, Typeface.BOLD)
                setPadding(0, dp(12), 0, dp(10))
                column.addView(this)
            }
        }
        label("LocalAICluster     /     USB", 15, true).setTextColor(teal)
        label("手机算力节点", 30, true)
        state = label("读取设备状态…", 16, true).apply {
            background = style(Color.WHITE)
            setPadding(dp(16), dp(20), dp(16), dp(20))
            setLineSpacing(dp(4).toFloat(), 1f)
        }
        fun slider(title: String, steps: Int, unit: String, scale: Int): SeekBar {
            val caption = label("", 16, true)
            return SeekBar(this).apply {
                min = 1
                max = steps
                setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                    override fun onStartTrackingTouch(bar: SeekBar) {}
                    override fun onStopTrackingTouch(bar: SeekBar) {}
                    override fun onProgressChanged(bar: SeekBar, p: Int, user: Boolean) {
                        caption.text = "$title    ${p * scale} $unit"
                    }
                })
                progress = 2
                column.addView(this)
            }
        }
        threads = slider("CPU 线程", 4, "", 1)
        budget = slider("内存软上限", 4, "MiB", 256)
        label("仅用于可信手机与已授权的 USB 电脑。设备上的其他应用可能访问本机端口。请保持供电，单次最多运行 90 秒。设备过热或内存不足时将自动停止。")
        fun action(title: String, primary: Boolean, click: () -> Unit) = Button(this).apply {
            text = title
            textSize = 16f
            setTextColor(if (primary) Color.WHITE else ink)
            background = style(if (primary) teal else Color.WHITE)
            setOnClickListener { click() }
            column.addView(this, LinearLayout.LayoutParams(-1, dp(52)).apply { topMargin = dp(12) })
        }
        start = action("启动 USB 节点", true) {
            if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(
                Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 12)
            } else if (canNotify(this)) {
                startForegroundService(Intent(this, NodeService::class.java)
                    .putExtra(THREADS, threads.progress).putExtra(BUDGET, budget.progress * 256))
            } else {
                Toast.makeText(this, "请先在系统设置中允许显示通知", Toast.LENGTH_LONG).show()
            }
        }
        stop = action("停止节点", false) {
            stopService(Intent(this, NodeService::class.java))
        }
        setContentView(scroll)
    }

    override fun onResume() {
        super.onResume()
        handler.post(object : Runnable {
            override fun run() {
                val running = getSystemService(NotificationManager::class.java)
                    .activeNotifications.any { it.id == NOTIFICATION && it.notification.channelId == CHANNEL }
                val resources = Resources(this@NodeActivity)
                val plugged = powered(this@NodeActivity)
                val label = when {
                    running -> "前台服务运行中"
                    !plugged -> "请先连接 USB 供电"
                    resources.blocked -> "资源不足，暂停启动"
                    else -> "已停止"
                }
                state.text = "$label\n可用内存 ${resources.free} MiB    热状态 ${resources.thermal}"
                start.isEnabled = !running && plugged && !resources.blocked
                stop.isEnabled = running
                threads.isEnabled = !running
                budget.isEnabled = !running
                for (button in listOf(start, stop)) button.alpha = if (button.isEnabled) 1f else 0.45f
                handler.postDelayed(this, 1000)
            }
        })
    }

    override fun onPause() {
        handler.removeCallbacksAndMessages(null)
        super.onPause()
    }
}
