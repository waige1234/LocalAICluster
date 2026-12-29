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
    private val pairing by lazy { getSharedPreferences("network", MODE_PRIVATE) }
    private var pending: String? = null
    private lateinit var state: TextView
    private lateinit var links: TextView
    private lateinit var identity: TextView
    private lateinit var toggle: Button
    private lateinit var forget: Button
    private var waiting = false
    private val teal = Color.rgb(12, 106, 91)
    private val ink = Color.rgb(22, 42, 48)
    private val muted = Color.rgb(68, 96, 98)
    private fun dp(px: Int) = (px * resources.displayMetrics.density).toInt()
    private fun style(fill: Int) = GradientDrawable().apply {
        setColor(fill)
        cornerRadius = dp(14).toFloat()
    }
    private fun code(pin: String) = pin.take(16).uppercase().chunked(4).joinToString(" ")
    private fun active() = getSystemService(NotificationManager::class.java).activeNotifications
        .firstOrNull { it.id == NOTIFICATION && it.notification.channelId == CHANNEL }?.notification

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val scroll = ScrollView(this).apply {
            setBackgroundColor(Color.rgb(242, 247, 246))
            fitsSystemWindows = true
        }
        val column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(22), dp(18), dp(22), dp(24))
        }
        scroll.addView(column)
        fun label(value: String, size: Int, color: Int, card: Boolean = false) = TextView(this).apply {
            text = value
            textSize = size.toFloat()
            setTextColor(color)
            if (size >= 18) setTypeface(typeface, Typeface.BOLD)
            setLineSpacing(dp(5).toFloat(), 1f)
            val p = if (card) dp(15) else 0
            if (card) background = style(Color.WHITE)
            setPadding(p, p, p, p)
            column.addView(this, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(12) })
        }
        fun action(click: () -> Unit) = Button(this).apply {
            textSize = 16f
            setOnClickListener { click() }
            column.addView(this, LinearLayout.LayoutParams(-1, dp(52)).apply { bottomMargin = dp(14) })
        }
        val phone = runCatching { Credentials().pin }.getOrNull()
        // The exported launcher can suggest an identity, never replace an existing pairing.
        if (phone != null && pairing.getString(DESKTOP, null) == null) {
            pending = intent.getStringExtra(DESKTOP)?.lowercase()?.takeIf { it.matches(Regex("[0-9a-f]{64}")) }
        }
        label("LocalAICluster     /     CPU", 15, teal)
        label("手机算力节点", 26, ink)
        state = label("", 17, ink, true)
        toggle = action {
            if (waiting) return@action
            if (active() != null) {
                stopService(Intent(this, NodeService::class.java))
            } else if (pending != null) {
                val candidate = pending!!
                AlertDialog.Builder(this).setTitle("首次配对")
                    .setMessage("请核对台式机识别码\n" + code(candidate) +
                        "\n\n配对后自动接受该电脑的局域网和 Tailscale 推理任务。")
                    .setNegativeButton("取消", null)
                    .setPositiveButton("配对并启动") { _, _ ->
                        pairing.edit().putString(DESKTOP, candidate).apply()
                        pending = null
                        launch()
                    }.show()
            } else launch()
        }
        links = label("", 15, ink, true)
        identity = label("", 14, muted)
        identity.contentDescription = "LAC-pin-" + (phone ?: "")
        identity.tag = phone?.let { code(it) } ?: "不可用"
        label("自动分配资源，支持独立任务和联合推理。保持供电，按主页键即可待命。断电、过热、内存不足或划掉应用会停止。", 14, muted)
        forget = action {
            if (active() != null || waiting) return@action
            AlertDialog.Builder(this).setTitle("解除配对并删除缓存模型？")
                .setNegativeButton("取消", null).setPositiveButton("解除配对") { _, _ ->
                    pairing.edit().clear().apply()
                    java.io.File(filesDir, "smol.gguf").delete()
                    intent.removeExtra(DESKTOP)
                    recreate()
                }.show()
        }.apply {
            text = "解除配对并清除缓存"
            setTextColor(muted)
            background = style(Color.TRANSPARENT)
        }
        setContentView(scroll)
    }

    private fun launch() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(
            Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 12)
            return
        }
        if (!canNotify(this)) {
            Toast.makeText(this, "请先在系统设置中允许显示通知", Toast.LENGTH_LONG).show()
            return
        }
        val snapshot = Resources(this, sensor.read(this))
        if (snapshot.blocked || !powered(this) || active() != null) return
        waiting = true
        startForegroundService(Intent(this, NodeService::class.java)
            .putExtra(DESKTOP, pairing.getString(DESKTOP, null))
            .putExtra(THREADS, snapshot.plan.threads).putExtra(BUDGET, snapshot.plan.limit))
        toggle.isEnabled = false
        toggle.postDelayed({ waiting = false; update() }, 1500)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, results)
        if (requestCode == 12 && results.firstOrNull() == PackageManager.PERMISSION_GRANTED) launch()
    }

    private fun update() {
        val active = active()
        val snapshot = Resources(this, sensor.read(this))
        val plan = snapshot.plan
        val plugged = powered(this)
        val heat = when (snapshot.thermal) { 0 -> "正常"; 1 -> "轻度"; else -> "偏热" }
        val status = when {
            active != null -> {
                val now = SystemClock.elapsedRealtime()
                val seconds = (now - active.extras.getLong(STARTED_AT, now)).coerceAtLeast(0) / 1000
                "持续运行  %02d:%02d:%02d".format(seconds / 3600, seconds / 60 % 60, seconds % 60)
            }
            waiting -> "正在启动…"
            !plugged -> "请连接电源"
            snapshot.blocked -> "内存不足或温度偏高，暂缓启动"
            else -> "就绪"
        }
        val count = active?.extras?.getInt(THREADS) ?: plan.threads
        val limit = active?.extras?.getInt(BUDGET) ?: plan.limit
        state.text = "$status    ·    热状态 $heat\n自动分配    $count 线程    $limit MiB\n可用内存    ${plan.free} / ${plan.total} MiB"
        val saved = pairing.getString(DESKTOP, null)
        val addresses = runCatching { routes() }.getOrDefault(emptyList())
        val lan = addresses.firstOrNull { it.isSiteLocalAddress }?.hostAddress ?: "未连接"
        val vpn = addresses.firstOrNull { !it.isSiteLocalAddress }?.hostAddress ?: "等待连接"
        links.text = if (saved != null) "局域网优先    $lan\nTailscale 备用    $vpn\n跨网联合推理可能产生较大流量"
            else "仅限可信 USB。通过台式机控制台首次配对后自动联网。"
        identity.text = "本机    " + identity.tag + "\n" + when {
            saved != null -> "已配对    " + code(saved)
            pending != null -> "待核对    " + code(pending!!)
            else -> "尚未配对"
        }
        toggle.text = when {
            active != null -> "停止节点"
            pending != null -> "核对并启动"
            else -> "启动节点"
        }
        toggle.isEnabled = !waiting && (active != null || plugged && !snapshot.blocked)
        toggle.setTextColor(if (active == null) Color.WHITE else teal)
        toggle.background = style(if (active == null) teal else Color.WHITE)
        toggle.alpha = if (toggle.isEnabled) 1f else 0.5f
        forget.visibility = if (saved != null && active == null && !waiting) android.view.View.VISIBLE else android.view.View.GONE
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
