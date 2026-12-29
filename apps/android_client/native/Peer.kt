package org.localaicluster.worker

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.io.*
import java.net.*
import java.security.*
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.Date
import java.util.concurrent.atomic.AtomicBoolean
import javax.net.ssl.*
import kotlin.concurrent.thread

internal const val DESKTOP = "desktop"
internal const val LAN = "lan"
internal const val WAN = "overlay"
private const val KEY = "cluster-ec-v2"
private const val HASH = "2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d"
private fun ByteArray.hex() = joinToString("") { "%02x".format(it) }
private fun X509Certificate.pin() = MessageDigest.getInstance("SHA-256").digest(encoded).hex()

internal class Credentials {
    private val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
    init {
        if (!store.containsAlias(KEY)) {
            val gen = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, "AndroidKeyStore")
            gen.initialize(KeyGenParameterSpec.Builder(KEY, KeyProperties.PURPOSE_SIGN or KeyProperties.PURPOSE_VERIFY)
                .setAlgorithmParameterSpec(java.security.spec.ECGenParameterSpec("secp256r1"))
                // Conscrypt passes the prehashed TLS transcript to the Keystore ECDSA signer.
                .setDigests(KeyProperties.DIGEST_NONE, KeyProperties.DIGEST_SHA256,
                    KeyProperties.DIGEST_SHA384, KeyProperties.DIGEST_SHA512)
                .setCertificateNotBefore(Date(System.currentTimeMillis() - 86400000L))
                .setCertificateNotAfter(Date(System.currentTimeMillis() + 5L * 365 * 86400000))
                .build())
            gen.generateKeyPair()
        }
    }
    private val cert = store.getCertificate(KEY) as X509Certificate
    val pin = cert.pin()
    fun context(desktop: String): SSLContext {
        require(desktop.matches(Regex("[0-9a-f]{64}")))
        val keys = object : X509ExtendedKeyManager() {
            override fun getClientAliases(t: String?, i: Array<out Principal>?) = null
            override fun getServerAliases(t: String?, i: Array<out Principal>?) =
                if (t == "EC" || t == "EC_EC") arrayOf(KEY) else null
            override fun chooseServerAlias(t: String?, i: Array<out Principal>?, s: Socket?) =
                getServerAliases(t, i)?.firstOrNull()
            override fun chooseEngineServerAlias(t: String?, i: Array<out Principal>?, e: SSLEngine?) =
                getServerAliases(t, i)?.firstOrNull()
            override fun chooseClientAlias(t: Array<out String>?, i: Array<out Principal>?, s: Socket?) = null
            override fun getCertificateChain(alias: String?) = arrayOf(cert)
            override fun getPrivateKey(alias: String?) = store.getKey(KEY, null) as PrivateKey
        }
        val trust = object : X509TrustManager {
            override fun getAcceptedIssuers() = emptyArray<X509Certificate>()
            override fun checkServerTrusted(c: Array<X509Certificate>, a: String) { throw CertificateException() }
            override fun checkClientTrusted(c: Array<X509Certificate>, a: String) {
                val other = c.firstOrNull() ?: throw CertificateException()
                other.checkValidity()
                if (other.pin() != desktop) throw CertificateException()
            }
        }
        return SSLContext.getInstance("TLSv1.2").apply { init(arrayOf(keys), arrayOf(trust), null) }
    }
}

private fun InetAddress.kind(): String {
    val ip = address
    if (this !is Inet4Address) return ""
    if (isLoopbackAddress) return "usb"
    if (isSiteLocalAddress) return LAN
    if (ip[0].toInt() == 100 && ip[1].toInt() in 64..127) return WAN
    return ""
}

internal fun routes(): List<InetAddress> =
    NetworkInterface.getNetworkInterfaces().toList().filter { it.isUp }.flatMap { dev ->
        dev.inetAddresses.toList().filter {
            (dev.name.startsWith("wlan") && it.kind() == LAN) ||
                (dev.name.startsWith("tun") && it.kind() == WAN)
        }
    }

internal class Peer(private val app: Context, private val threads: Int, private val memory: Int,
                    private val desktop: String) {
    private val busy = AtomicBoolean()
    private external fun generate(file: String, threads: Int, steps: Int, input: ByteArray): ByteArray?
    private fun valid(file: File): Boolean {
        if (file.length() != 105454432L) return false
        val sha = MessageDigest.getInstance("SHA-256")
        file.inputStream().use {
            val buffer = ByteArray(65536)
            while (true) {
                val n = it.read(buffer)
                if (n < 0) break
                sha.update(buffer, 0, n)
            }
        }
        return sha.digest().hex() == HASH
    }
    private fun independent(input: DataInputStream, output: DataOutputStream) {
        val model = File(app.filesDir, "smol.gguf")
        if (!valid(model)) {
            output.writeByte(0)
            val temp = File(app.filesDir, "smol.part")
            try {
                temp.outputStream().use {
                    var left = 105454432
                    val data = ByteArray(65536)
                    while (left > 0) {
                        val n = input.read(data, 0, minOf(left, data.size))
                        require(n > 0)
                        it.write(data, 0, n)
                        left -= n
                    }
                }
                require(valid(temp) && temp.renameTo(model))
            } finally { temp.delete() }
        }
        output.writeByte(1)
        val n = input.readUnsignedShort()
        val steps = input.readUnsignedByte()
        require(n in 1..4096 && steps in 1..64)
        val prompt = ByteArray(n).also { input.readFully(it) }
        val reply = generate(model.path, threads, steps, prompt) ?: error("decode")
        output.writeShort(reply.size)
        output.write(reply)
    }
    private fun session(tls: SSLSocket, kind: String) {
        require(tls.inetAddress.kind() == kind)
        tls.soTimeout = 6000
        tls.tcpNoDelay = true
        tls.startHandshake()
        val input = DataInputStream(tls.inputStream)
        val output = DataOutputStream(tls.outputStream)
        require(input.readByte().toInt() == 1)
        output.writeByte(1)
        val cmd = input.readUnsignedByte()
        val plan = Resources(app).plan
        require(!plan.blocked)
        when (cmd) {
            3 -> {
                output.writeShort(minOf(threads, plan.threads))
                output.writeShort(minOf(memory, plan.limit, 65535))
                output.writeByte(3)
                val first = input.readUnsignedByte()
                val hints = first == 114 // 'r' requests two IPv4 hints from this authenticated peer.
                output.writeByte(if (hints) 82 else first)
                repeat(2) { output.writeByte(input.readUnsignedByte()) }
                val sample = ByteArray(131072)
                input.readFully(sample)
                output.writeByte(1)
                output.write(sample)
                if (hints) {
                    val ips = runCatching { routes() }.getOrDefault(emptyList())
                    for (type in listOf(LAN, WAN)) output.write(ips.firstOrNull { it.kind() == type }?.address ?: ByteArray(4))
                }
            }
            4 -> {
                tls.soTimeout = 30000
                independent(input, output)
            }
            2 -> {
                tls.soTimeout = 60000
                Socket("127.0.0.1", 50052).use { cpu ->
                    cpu.tcpNoDelay = true
                    output.writeByte(2)
                    val back = thread(isDaemon = true) {
                        try { cpu.getInputStream().copyTo(output, 65536) }
                        catch (_: IOException) {}
                        finally { runCatching { tls.close() } }
                    }
                    try { input.copyTo(cpu.getOutputStream(), 65536) }
                    finally { cpu.close(); back.join(1000) }
                }
            }
        }
    }
    // Lifecycle belongs to the dedicated foreground service process.
    fun serve() {
        val ctx = Credentials().context(desktop)
        val listeners = mutableMapOf<InetAddress, SSLServerSocket>()
        while (true) {
            val wanted = runCatching { routes() }.getOrDefault(emptyList()) +
                InetAddress.getByName("127.0.0.1")
            for (ip in listeners.keys.toList()) {
                if (ip !in wanted || listeners[ip]?.isClosed == true) listeners.remove(ip)?.close()
            }
            for (ip in wanted) {
                if (ip in listeners) continue
                try {
                    val port = if (ip.isLoopbackAddress) 50055 else 50168
                    val socket = ctx.serverSocketFactory.createServerSocket(port, 3, ip) as SSLServerSocket
                    socket.enabledProtocols = arrayOf("TLSv1.2")
                    socket.needClientAuth = true
                    listeners[ip] = socket
                    thread(isDaemon = true) {
                        try {
                            while (!socket.isClosed) {
                                val client = socket.accept() as SSLSocket
                                client.use {
                                    if (busy.compareAndSet(false, true)) {
                                        try { session(it, ip.kind()) }
                                        catch (_: Exception) {}
                                        finally { busy.set(false) }
                                    }
                                }
                            }
                        } catch (_: IOException) {} finally { socket.close() }
                    }
                } catch (_: IOException) {}
            }
            Thread.sleep(3000)
        }
    }
}
