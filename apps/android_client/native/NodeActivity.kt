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
    private val sensor = Headroom()
    private lateinit var continuous: CheckBox
    private lateinit var auto: CheckBox
    private lateinit var advice: TextView
    private lateinit var state: TextView
    private lateinit var start: Button
    private lateinit var stop: Button
    private lateinit var threads: SeekBar
    private lateinit var budget: SeekBar
    private lateinit var lan: CheckBox
    private lateinit var wan: CheckBox
    private lateinit var joint: CheckBox
    private lateinit var trust: CheckBox
    private lateinit var links: TextView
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
            setPadding(dp(21), dp(14), dp(21), dp(18))
        }
        scroll.addView(column)
        fun label(value: String, size: Int = 15, strong: Boolean = false): TextView {
            return TextView(this).apply {
                text = value
                textSize = size.toFloat()
                setTextColor(ink)
                if (strong) setTypeface(typeface, Typeface.BOLD)
                setPadding(0, dp(7), 0, dp(6))
                column.addView(this)
            }
        }
        label("LocalAICluster     /     CPU", 15, true).setTextColor(teal)
        label("手机算力节点", 25, true)
        state = label("读取设备状态…", 16, true).apply {
            background = style(Color.WHITE)
            setPadding(dp(14), dp(12), dp(14), dp(12))
            setLineSpacing(dp(4).toFloat(), 1f)
        }
        val pairing = getSharedPreferences("network", MODE_PRIVATE)
        val saved = pairing.getString(DESKTOP, null)
        val candidate = intent.getStringExtra(DESKTOP)?.lowercase()
            ?.takeIf { it.matches(Regex("[0-9a-f]{64}")) } ?: saved
        val phone = runCatching { Credentials().pin }.getOrNull()
        fun toggle(title: String) = CheckBox(this).apply {
            text = title
            setTextColor(teal)
            textSize = 15f
            column.addView(this)
        }
        val paired = candidate != null && phone != null
        trust = toggle(if (paired) "信任台式机  " + candidate!!.take(16).uppercase().chunked(4).joinToString(" ")
            else "在台式机控制台通过 USB 配对后可联网").apply {
            isChecked = paired && candidate == saved
            isEnabled = paired
            tag = paired
        }
        links = label("", 13)
        links.contentDescription = "LAC-pin-" + (phone ?: "")
        links.tag = phone?.take(16)?.uppercase()?.chunked(4)?.joinToString(" ") ?: "不可用"
        lan = toggle("局域网  ·  Wi-Fi")
        wan = toggle("跨网私网  ·  Tailscale")
        joint = toggle("允许跨网联合推理（流量较高）")
        trust.setOnCheckedChangeListener { _, _ -> update() }
        wan.setOnCheckedChangeListener { _, _ -> update() }
        continuous = CheckBox(this).apply {
            text = "持续运行  ·  取消勾选仅测试 90 秒"
            textSize = 16f
            setTextColor(teal)
            isChecked = true
            column.addView(this)
        }
        auto = CheckBox(this).apply {
            text = "自动分配 CPU 和内存"
            textSize = 17f
            setTextColor(teal)
            isChecked = true
            setOnCheckedChangeListener { _, _ -> update() }
            column.addView(this)
        }
        advice = label("", 14)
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
                progress = steps
                column.addView(this)
            }
        }
        threads = slider("CPU 线程", 2, "", 1)
        budget = slider("内存软上限", 2, "MiB", 128).apply { min = 2 }
        label("请核对双方识别码。独立任务首次缓存约 105 MB 模型。仅连接可信 USB 电脑，本机其他应用可能访问本机端口。断电、过热、内存不足或划掉应用会停止。", 13)
        fun action(title: String, primary: Boolean, click: () -> Unit) = Button(this).apply {
            text = title
            textSize = 16f
            setTextColor(if (primary) Color.WHITE else ink)
            background = style(if (primary) teal else Color.WHITE)
            setOnClickListener { click() }
            column.addView(this, LinearLayout.LayoutParams(-1, dp(52)).apply { topMargin = dp(12) })
        }
        start = action("启动节点", true) {
            update()
            if (!start.isEnabled) return@action
            if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(
                Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 12)
            } else if (canNotify(this)) {
                val approved = if (trust.isChecked) candidate else null
                pairing.edit().putString(DESKTOP, approved).apply()
                startForegroundService(Intent(this, NodeService::class.java)
                    .putExtra(DESKTOP, approved).putExtra(LAN, approved != null && lan.isChecked)
                    .putExtra(WAN, approved != null && wan.isChecked)
                    .putExtra(JOINT, wan.isChecked && joint.isChecked)
                    .putExtra(CONTINUOUS, continuous.isChecked)
                    .putExtra(THREADS, threads.progress).putExtra(BUDGET, budget.progress * 128))
            } else {
                Toast.makeText(this, "请先在系统设置中允许显示通知", Toast.LENGTH_LONG).show()
            }
        }
        stop = action("停止节点", false) {
            stopService(Intent(this, NodeService::class.java))
        }
        action("解除配对并清除本机模型缓存", false) {
            if (stop.isEnabled) {
                Toast.makeText(this, "请先停止节点", Toast.LENGTH_SHORT).show()
            } else {
                pairing.edit().clear().apply()
                java.io.File(filesDir, "smol.gguf").delete()
                intent.removeExtra(DESKTOP)
                recreate()
            }
        }
        setContentView(scroll)
    }

    private fun update() {
        val active = getSystemService(NotificationManager::class.java).activeNotifications
            .firstOrNull { it.id == NOTIFICATION && it.notification.channelId == CHANNEL }?.notification
        val snapshot = Resources(this, sensor.read(this))
        val plan = snapshot.plan
        val plugged = powered(this)
        val heat = when (snapshot.thermal) { 0 -> "正常"; 1 -> "轻度"; else -> "偏热" }
        val status = when {
            active != null -> {
                val now = SystemClock.elapsedRealtime()
                val seconds = (now - active.extras.getLong(STARTED_AT, now)).coerceAtLeast(0) / 1000
                val mode = if (active.extras.getBoolean(CONTINUOUS)) "持续运行" else "限时测试"
                "$mode  %02d:%02d:%02d".format(seconds / 3600, seconds / 60 % 60, seconds % 60)
            }
            !plugged -> "请连接 USB 供电"
            snapshot.blocked -> "内存不足或温度偏高，暂缓启动"
            else -> "就绪"
        }
        val cpu = plan.headroom?.let { "系统余量 " + it.toInt() + "%" } ?: "系统未提供空闲率"
        state.text = "$status    ·    热状态 $heat" + (if (snapshot.saver) "    省电中" else "") +
            "\nCPU  " + plan.cores + " 个逻辑核    ·    $cpu" +
            "\n内存  可用 " + plan.free + " / " + plan.total + " MiB"
        val count = active?.extras?.getInt(THREADS) ?: 0
        val limit = active?.extras?.getInt(BUDGET) ?: 0
        val running = active != null
        threads.max = maxOf(plan.maxThreads, count)
        budget.max = maxOf(2, plan.limit / 128, limit / 128)
        if (running && count > 0 && limit > 0) {
            threads.progress = count
            budget.progress = limit / 128
        } else if (!running && auto.isChecked) {
            threads.progress = plan.threads
            budget.progress = maxOf(2, plan.limit / 128)
        }
        val basis = if (plan.headroom == null) "无余量读数，保守使用至多 2 线程" else "按 CPU 余量和热状态估算"
        advice.text = when {
            running -> "下方为本次生效值。停止后可重新分配。"
            snapshot.blocked -> "暂不可启动。为系统预留 " + plan.reserve + " MiB。"
            else -> basis + "，预留 " + plan.reserve + " MiB。\n建议 " +
                plan.threads + " 线程 · " + plan.limit + " MiB，启动后固定。"
        }
        start.isEnabled = !running && plugged && !snapshot.blocked
        stop.isEnabled = running
        trust.isEnabled = !running && trust.tag == true
        lan.isEnabled = !running && trust.isChecked
        wan.isEnabled = lan.isEnabled
        joint.isEnabled = wan.isEnabled && wan.isChecked
        if (active != null) {
            lan.isChecked = active.extras.getBoolean(LAN)
            wan.isChecked = active.extras.getBoolean(WAN)
            joint.isChecked = active.extras.getBoolean(JOINT)
        }
        val addresses = runCatching { routes(true, true).joinToString("  ") { it.hostAddress ?: "" } }.getOrDefault("")
        links.text = "本机  " + links.tag + "\n网络地址  " + addresses.ifEmpty { "无" }
        continuous.isEnabled = !running
        if (active != null) continuous.isChecked = active.extras.getBoolean(CONTINUOUS)
        auto.isEnabled = !running
        threads.isEnabled = !running && !auto.isChecked
        budget.isEnabled = threads.isEnabled
        for (button in listOf(start, stop)) button.alpha = if (button.isEnabled) 1f else 0.45f
    }

    override fun onResume() {
        super.onResume()
        handler.post(object : Runnable {
            override fun run() {
                update()
                handler.postDelayed(this, 1000)
            }
        })
    }

    override fun onPause() {
        handler.removeCallbacksAndMessages(null)
        super.onPause()
    }
}
