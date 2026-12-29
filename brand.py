#!/usr/bin/env python3
"""Перед сборкой: своё название, без времени и рекламы.  python3 brand.py "Название" """
import re, sys
from pathlib import Path

name = sys.argv[1].strip() if len(sys.argv) > 1 else ""
if not re.fullmatch(r"[\w .\-]{1,30}", name):
    sys.exit("Название: до 30 букв, цифр, пробелов, точек или дефисов")

MAIN = Path("app/src/main")
UI = MAIN / "java/com/payloadtunnel/ui"

def edit(path, pattern, new):
    text = path.read_text(encoding="utf-8")
    text, n = re.subn(pattern, lambda m: new, text, flags=re.S)
    if not n:
        sys.exit(f"Не найдено в {path}: {pattern}")
    path.write_text(text, encoding="utf-8")

edit(MAIN / "res/values/strings.xml", r'(?<=name="app_name">)[^<]*', name)
edit(UI / "HomeScreen.kt", r'"Jat Vpn"', f'"{name}"')
edit(UI / "HomeScreen.kt", r"TimeChip\(shownTime, outOfTime, onWatchAd\)\n", "\n")
edit(UI / "AccountScreen.kt", r"// Time\n.*?(?=// Share net)", "")
edit(UI / "AccountScreen.kt", r"Share this ID with the admin to get more time\.", "Send this ID to the admin to get access.")
edit(UI / "AccountScreen.kt", r'"Jat Vpn \$\{BuildConfig\.VERSION_NAME\} · just another tunnel vpn"', f'"{name} ${{BuildConfig.VERSION_NAME}}"')
edit(MAIN / "java/com/payloadtunnel/App.kt", r"[ \t]*runCatching \{ com\.startapp[^\n]*\n", "")
edit(Path("app/build.gradle.kts"), r'[ \t]*implementation\("com\.startapp:[^\n]*\n', "")
(UI / "AdManager.kt").write_text("""package com.payloadtunnel.ui

import android.app.Activity

class AdManager(@Suppress("UNUSED_PARAMETER") activity: Activity) {
    fun showRewarded(onLoading: (Boolean) -> Unit, onReward: () -> Unit, onError: (String) -> Unit) {}
}
""", encoding="utf-8")
# быстрее подключение и отключение
CORE = MAIN / "java/com/payloadtunnel"
edit(CORE / "core/ProxyHandshake.kt", r"NEXT_RESPONSE_TIMEOUT_MS = 5_000", "NEXT_RESPONSE_TIMEOUT_MS = 1_500")
edit(CORE / "vpn/TunnelVpnService.kt", r"if \(!checkTimeBeforeConnect\(\)\) \{\s*shutdown\(null\)\s*return\s*\}", "")
edit(CORE / "vpn/TunnelVpnService.kt", r"runCatching \{ Graph\.api\.heartbeat\(Graph\.session\.deviceId, connected = false\) \}", "")
# проверка ключа SSH-сервера
def after(path, anchor, extra):
    text = path.read_text(encoding="utf-8")
    if anchor not in text:
        sys.exit(f"Не найдено в {path}: {anchor}")
    path.write_text(text.replace(anchor, anchor + extra, 1), encoding="utf-8")

PROFILE = CORE / "data/Profile.kt"
after(PROFILE, "val remoteDns: Boolean = true,", '\n    val hostKey: String = "",')
after(PROFILE, 'remoteDns = o.optBoolean("remoteDns", true),', '\n                hostKey = o.optString("hostKey"),')
SSHK = CORE / "core/SshConnection.kt"
after(SSHK, "val jsch = JSch()", "\n            jsch.hostKeyRepository = PinnedHostKeys(profile.hostKey)")
edit(SSHK, r'setConfig\("StrictHostKeyChecking", "no"\)', 'setConfig("StrictHostKeyChecking", if (profile.hostKey.isBlank()) "no" else "yes")')
with SSHK.open("a", encoding="utf-8") as f:
    f.write("""
private class PinnedHostKeys(expected: String) : com.jcraft.jsch.HostKeyRepository {
    private val pins = Regex("SHA256:[A-Za-z0-9+/]{43}").findAll(expected).map { it.value }.toSet()
    private val required = expected.isNotBlank()

    override fun check(host: String?, key: ByteArray?): Int {
        val hash = java.security.MessageDigest.getInstance("SHA-256").digest(key ?: ByteArray(0))
        val seen = "SHA256:" + android.util.Base64.encodeToString(hash, android.util.Base64.NO_WRAP or android.util.Base64.NO_PADDING)
        AppLog.i("Server key " + seen)
        if (!required || seen in pins) return com.jcraft.jsch.HostKeyRepository.OK
        AppLog.w("Server key does not match. Password was not sent.")
        return com.jcraft.jsch.HostKeyRepository.CHANGED
    }

    override fun add(hostkey: com.jcraft.jsch.HostKey?, ui: UserInfo?) {}
    override fun remove(host: String?, type: String?) {}
    override fun remove(host: String?, type: String?, key: ByteArray?) {}
    override fun getKnownHostsRepositoryID(): String = "panel"
    override fun getHostKey(): Array<com.jcraft.jsch.HostKey> = emptyArray()
    override fun getHostKey(host: String?, type: String?): Array<com.jcraft.jsch.HostKey> = emptyArray()
}
""")
with open("app/proguard-rules.pro", "a", encoding="utf-8") as f:
    f.write("\n-dontwarn com.google.errorprone.annotations.**\n")
# значок приложения из icon.png (лежит в корне репозитория)
import os, shutil
if os.path.exists("icon.png"):
    res = "app/src/main/res"
    os.makedirs(res + "/drawable-nodpi", exist_ok=True)
    shutil.copy("icon.png", res + "/drawable-nodpi/ic_app_art.png")
    head = '<?xml version="1.0" encoding="utf-8"?>\n'
    ns = 'xmlns:android="http://schemas.android.com/apk/res/android"'
    with open(res + "/drawable/ic_launcher.xml", "w", encoding="utf-8") as f:
        f.write(head + f'<bitmap {ns} android:src="@drawable/ic_app_art" />\n')
    with open(res + "/drawable-v26/ic_launcher.xml", "w", encoding="utf-8") as f:
        f.write(head + f'<adaptive-icon {ns}>\n'
                '    <background android:drawable="@drawable/ic_app_art" />\n'
                '    <foreground android:drawable="@android:color/transparent" />\n'
                '</adaptive-icon>\n')
    print("OK: icon")
# VLESS: проверять сертификат сервера (для SSH защитой служат отпечатки ключа)
def vless_tls(path, old, new):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert text.count(old) == 1, (path, old)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new))

core = "app/src/main/java/com/payloadtunnel/core/"
vless_tls(core + "Tls.kt",
          "timeoutMs: Int = 15_000): SSLSocket {",
          "timeoutMs: Int = 15_000, verifyNames: List<String> = emptyList()): SSLSocket {")
vless_tls(core + "Tls.kt",
          "val ssl = context.socketFactory.createSocket(plain, sni, port, true) as SSLSocket",
          "val factory = if (verifyNames.isEmpty()) context.socketFactory\n"
          "            else javax.net.ssl.SSLSocketFactory.getDefault() as javax.net.ssl.SSLSocketFactory\n"
          "        val ssl = factory.createSocket(plain, sni, port, true) as SSLSocket")
vless_tls(core + "Tls.kt",
          "ssl.startHandshake()\n",
          "ssl.startHandshake()\n"
          "        if (verifyNames.isNotEmpty()) {\n"
          "            val verifier = javax.net.ssl.HttpsURLConnection.getDefaultHostnameVerifier()\n"
          "            if (verifyNames.none { verifier.verify(it, ssl.session) }) {\n"
          "                ssl.close()\n"
          "                throw javax.net.ssl.SSLPeerUnverifiedException(\"Server certificate does not match\")\n"
          "            }\n"
          "        }\n")
vless_tls(core + "VlessUpstream.kt",
          "Tls.wrap(raw, sni, profile.sshPort, timeoutMs)",
          "Tls.wrap(raw, sni, profile.sshPort, timeoutMs, listOf(sni, wsHost, profile.sshHost))")
print("OK: vless tls")
# счётчик оплаты над кнопкой подключения (дата приходит из панели)
profile_kt = "app/src/main/java/com/payloadtunnel/data/Profile.kt"
home_kt = "app/src/main/java/com/payloadtunnel/ui/HomeScreen.kt"
vless_tls(profile_kt, 'val hostKey: String = "",', 'val hostKey: String = "",\n    val paidUntil: String = "",')
vless_tls(profile_kt, 'hostKey = o.optString("hostKey"),', 'hostKey = o.optString("hostKey"),\n                paidUntil = o.optString("paidUntil"),')
with open(home_kt, encoding="utf-8") as f:
    home = f.read()
import re as _re
home, n = _re.subn(r"(\n[ \t]*)(Spacer\(Modifier\.height\(10\.dp\)\))", r"\1selected?.let { PaidChip(it.paidUntil) }\1\2", home, count=1)
assert n == 1, "HomeScreen: no place for PaidChip"
home += """
@Composable
private fun PaidChip(paidUntil: String) {
    val fmt = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US)
    val end = runCatching { fmt.parse(paidUntil) }.getOrNull() ?: return
    // доступ действует до конца оплаченного дня; счётчик тикает каждую секунду
    val deadline = end.time + 86_400_000L
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(paidUntil) {
        while (true) {
            now = System.currentTimeMillis()
            delay(1000)
        }
    }
    val left = (deadline - now) / 1000
    val days = left / 86_400
    val clock = String.format(java.util.Locale.US, "%02d:%02d:%02d", left % 86_400 / 3600, left % 3600 / 60, left % 60)
    val soon = days < 5  // пора продлевать: на счётчике появляется кнопка
    val context = androidx.compose.ui.platform.LocalContext.current
    val color = if (left <= 0) Failed else if (days < 3) Working else Lime
    val text = if (left <= 0) "Оплата закончилась" else "Осталось " + days + " дн. " + clock
    Row(
        Modifier.clip(CircleShape).background(Color.White.copy(alpha = 0.05f))
            .border(1.dp, color.copy(alpha = 0.4f), CircleShape)
            .then(if (soon) Modifier.clickable { askRenew(context) } else Modifier)
            .padding(horizontal = 14.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Icons.Filled.Timer, null, tint = color, modifier = Modifier.size(16.dp))
        Spacer(Modifier.width(8.dp))
        Text(text, color = TextPrimary, fontSize = 14.sp, fontWeight = FontWeight.Medium)
        if (soon) {
            Spacer(Modifier.width(10.dp))
            Text("Продлить", color = Lime, fontSize = 14.sp, fontWeight = FontWeight.Bold)
        }
    }
}

/** Просьба о продлении уходит владельцу через бота: ссылка несёт короткий ID. */
private fun askRenew(context: android.content.Context) {
    val link = android.content.Intent(
        android.content.Intent.ACTION_VIEW,
        android.net.Uri.parse("https://t.me/ApkFreeternet_bot?start=" + com.payloadtunnel.Graph.session.deviceId.take(8)),
    )
    if (runCatching { context.startActivity(link) }.isFailure) {
        android.widget.Toast.makeText(context, "Не удалось открыть Телеграм", android.widget.Toast.LENGTH_LONG).show()
    }
}
"""
with open(home_kt, "w", encoding="utf-8") as f:
    f.write(home)
print("OK: paid chip")
# не работать, если дата и время в телефоне выставлены не автоматически
ui = "app/src/main/java/com/payloadtunnel/ui/"
vless_tls(ui + "MainActivity.kt",
          "    private fun compromised(): Boolean",
          "    private val autoTimeOff = mutableStateOf(false)\n\n"
          "    private fun isAutoTimeOff(): Boolean =\n"
          "        android.provider.Settings.Global.getInt(contentResolver, android.provider.Settings.Global.AUTO_TIME, 1) == 0\n\n"
          "    private fun compromised(): Boolean")
vless_tls(ui + "MainActivity.kt",
          "if (compromised()) killApp()\n",
          "if (compromised()) killApp()\n"
          "        autoTimeOff.value = isAutoTimeOff()\n"
          "        if (autoTimeOff.value) TunnelVpnService.disconnect(this)\n")
vless_tls(ui + "MainActivity.kt",
          "sessionState == Session.State.BANNED ->",
          "autoTimeOff.value -> AutoTimeScreen {\n"
          "                startActivity(android.content.Intent(android.provider.Settings.ACTION_DATE_SETTINGS))\n"
          "            }\n"
          "            sessionState == Session.State.BANNED ->")
with open(ui + "GateScreens.kt", "a", encoding="utf-8") as f:
    f.write("""
@Composable
fun AutoTimeScreen(onOpenSettings: () -> Unit) {
    AppBackground {
        Column(
            Modifier.fillMaxSize().padding(32.dp),
            horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center,
        ) {
            Logo(72)
            Spacer(Modifier.height(20.dp))
            Text("Включите автоматическую дату и время", color = TextPrimary, fontSize = 20.sp, fontWeight = FontWeight.SemiBold,
                textAlign = androidx.compose.ui.text.style.TextAlign.Center)
            Spacer(Modifier.height(24.dp))
            PrimaryButton("Открыть настройки", onClick = onOpenSettings)
        }
    }
}
""")
print("OK: auto time")
# просить телефон не экономить батарею на приложении, чтобы VPN не выключался
vless_tls("app/src/main/AndroidManifest.xml",
          '<uses-permission android:name="android.permission.POST_NOTIFICATIONS" />',
          '<uses-permission android:name="android.permission.POST_NOTIFICATIONS" />\n'
          '    <uses-permission android:name="android.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS" />')
vless_tls(ui + "MainActivity.kt",
          "    private fun connect(profile: Profile) {\n",
          "    private var batteryAsked = false\n"
          "    private var batteryPending: Profile? = null\n"
          "    private val batteryRequest = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {\n"
          "        val profile = batteryPending\n"
          "        batteryPending = null\n"
          "        if (profile != null) connect(profile)\n"
          "    }\n\n"
          "    private fun askBattery(profile: Profile): Boolean {\n"
          "        val power = getSystemService(android.os.PowerManager::class.java)\n"
          "        if (batteryAsked || power.isIgnoringBatteryOptimizations(packageName)) return false\n"
          "        batteryAsked = true\n"
          "        batteryPending = profile\n"
          "        val request = android.content.Intent(\n"
          "            android.provider.Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,\n"
          "            android.net.Uri.parse(\"package:\" + packageName),\n"
          "        )\n"
          "        return runCatching { batteryRequest.launch(request) }.isSuccess\n"
          "    }\n\n"
          "    private fun connect(profile: Profile) {\n"
          "        if (askBattery(profile)) return\n")
print("OK: battery")
# меню (три черточки слева вверху): пункт «Оптимизация батареи»
account_kt = ui + "AccountScreen.kt"
vless_tls(account_kt, "            // Your ID", "            BatteryRows()\n\n            // Your ID")
with open(account_kt, "a", encoding="utf-8") as f:
    f.write("""
@Composable
private fun BatteryRows() {
    val context = LocalContext.current
    fun open(intent: android.content.Intent): Boolean = runCatching { context.startActivity(intent) }.isSuccess
    val appPage = android.content.Intent(
        android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
        android.net.Uri.parse("package:" + context.packageName),
    )
    // на этих телефонах есть отдельный список «Автозапуск»
    val autostart = when (android.os.Build.MANUFACTURER.lowercase()) {
        "xiaomi" -> "com.miui.securitycenter" to "com.miui.permcenter.autostart.AutoStartManagementActivity"
        "huawei", "honor" -> "com.huawei.systemmanager" to "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity"
        "oppo", "realme" -> "com.coloros.safecenter" to "com.coloros.safecenter.permission.startup.StartupAppListActivity"
        "vivo" -> "com.vivo.permissionmanager" to "com.vivo.permissionmanager.activity.BgStartUpManagerActivity"
        else -> null
    }
    RowAction(Icons.Filled.Shield, "Оптимизация батареи", "Чтобы VPN не выключался: Батарея → Без ограничений") { open(appPage) }
    if (autostart != null) {
        RowAction(Icons.Filled.Refresh, "Автозапуск", "Включите это приложение в списке") {
            val screen = android.content.Intent().setClassName(autostart.first, autostart.second)
            if (!open(screen)) open(appPage)
        }
    }
}
""")
print("OK: battery menu")
# меню: пункт «Персональный DNS» (сам выключить его приложение не может, Android не разрешает)
vless_tls(account_kt, "import androidx.compose.material.icons.filled.Refresh\n",
          "import androidx.compose.material.icons.filled.Dns\nimport androidx.compose.material.icons.filled.Refresh\n")
vless_tls(account_kt, "            BatteryRows()\n", "            BatteryRows()\n            PrivateDnsRow()\n")
with open(account_kt, "a", encoding="utf-8") as f:
    f.write("""
/** off, opportunistic (автоматически), hostname (свой сервер) или null, если телефон не говорит. */
private fun privateDnsMode(context: Context): String? = runCatching {
    android.provider.Settings.Global.getString(context.contentResolver, "private_dns_mode") ?: "opportunistic"
}.getOrNull()

@Composable
private fun PrivateDnsRow() {
    if (android.os.Build.VERSION.SDK_INT < 28) return // раньше Android 9 этой настройки нет
    val context = LocalContext.current
    var mode by remember { mutableStateOf(privateDnsMode(context)) }
    androidx.compose.runtime.LaunchedEffect(Unit) {
        while (true) {
            kotlinx.coroutines.delay(1000)
            mode = privateDnsMode(context)
        }
    }
    val path = if (android.os.Build.MANUFACTURER.equals("samsung", ignoreCase = true))
        "Другие настройки → Персональный DNS-сервер → Выключено"
    else "Персональный DNS-сервер → Выключить"
    val subtitle = when (mode) {
        "off" -> "✓ Выключен, всё правильно"
        "opportunistic" -> "Сейчас: автоматически. Нажмите: " + path
        "hostname" -> "Сейчас включён. Нажмите: " + path
        else -> "Нажмите: " + path
    }
    RowAction(Icons.Filled.Dns, "Выключить персональный DNS", subtitle) {
        val opened = listOf(
            android.provider.Settings.ACTION_WIRELESS_SETTINGS,
            android.provider.Settings.ACTION_SETTINGS,
        ).any { action -> runCatching { context.startActivity(android.content.Intent(action)) }.isSuccess }
        Toast.makeText(context, if (opened) path else "Откройте настройки телефона: " + path, Toast.LENGTH_LONG).show()
    }
}
""")
print("OK: private dns menu")
# версия приложения под названием на главном экране
title = f'Text("{name}", color = TextPrimary, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)'
vless_tls(home_kt, "            " + title + "\n",
          "            Column(horizontalAlignment = Alignment.CenterHorizontally) {\n"
          "                " + title + "\n"
          '                Text("v" + com.payloadtunnel.BuildConfig.VERSION_NAME, color = TextSecondary, fontSize = 11.sp)\n'
          "            }\n")
print("OK: version")
# Новый год: снег, гирлянда и поздравление. Сами включаются 20 декабря и выключаются после 14 января
with open(ui + "NewYear.kt", "w", encoding="utf-8") as f:
    f.write("""package com.payloadtunnel.ui

import android.content.Context
import android.os.PowerManager
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.State
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.withFrameMillis
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.util.Calendar
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin
import kotlin.random.Random
import kotlinx.coroutines.delay

/** Поздравление на эту дату или null, если праздники прошли. */
internal fun holidayText(now: Calendar): String? {
    val year = now.get(Calendar.YEAR)
    val day = now.get(Calendar.DAY_OF_MONTH)
    return when (now.get(Calendar.MONTH)) {
        Calendar.DECEMBER -> if (day >= 20) "С наступающим ${year + 1} годом!" else null
        Calendar.JANUARY -> if (day <= 14) "С Новым $year годом!" else null
        else -> null
    }
}

/** Секунды для анимации, около 30 кадров в секунду. На свёрнутом экране и в энергосбережении стоят. */
@Composable
private fun holidayClock(): State<Float> {
    val context = LocalContext.current
    val time = remember { mutableStateOf(0f) }
    LaunchedEffect(Unit) {
        val power = context.getSystemService(Context.POWER_SERVICE) as? PowerManager
        if (power?.isPowerSaveMode == true) return@LaunchedEffect
        val start = withFrameMillis { it }
        while (true) {
            time.value = withFrameMillis { it - start } / 1000f
            delay(25)
        }
    }
    return time
}

private class Flake(val x: Float, val y: Float, val size: Float, val speed: Float, val phase: Float)

/** Снег позади содержимого экрана. */
@Composable
internal fun Snow() {
    if (remember { holidayText(Calendar.getInstance()) } == null) return
    val time = holidayClock()
    val flakes = remember {
        val random = Random(2027)
        List(45) {
            val near = random.nextFloat()
            Flake(random.nextFloat(), random.nextFloat(), 1f + near * 1.8f, 0.025f + near * 0.045f, random.nextFloat() * 6.28f)
        }
    }
    Canvas(Modifier.fillMaxSize()) {
        val t = time.value
        flakes.forEach { f ->
            val y = (f.y + t * f.speed) % 1f * (size.height + 20f) - 10f
            val x = f.x * size.width + sin(t * 0.7f + f.phase) * 10.dp.toPx()
            drawCircle(Color.White.copy(alpha = 0.18f + f.size * 0.13f), f.size.dp.toPx(), Offset(x, y))
        }
    }
}

/** Гирлянда и поздравление под названием. */
@Composable
internal fun HolidayBanner() {
    val text = remember { holidayText(Calendar.getInstance()) } ?: return
    val time = holidayClock()
    val colors = remember { listOf(Color(0xFFFF5252), Color(0xFFFFD740), Color(0xFF69F0AE), Color(0xFF40C4FF), Color(0xFFFF80AB)) }
    Canvas(Modifier.fillMaxWidth().padding(horizontal = 16.dp).height(24.dp)) {
        val t = time.value
        val arcs = 4
        val arc = size.width / arcs
        val sag = 11.dp.toPx()
        val top = 2.dp.toPx()
        fun point(n: Int, u: Float) = Offset((n + u) * arc, top + sag * 4f * u * (1f - u))
        for (n in 0 until arcs) {
            for (step in 0 until 12) {
                drawLine(Color(0xFF5F7A3A), point(n, step / 12f), point(n, (step + 1) / 12f), strokeWidth = 1.2.dp.toPx())
            }
            for (k in 0 until 4) {
                val number = n * 4 + k
                val color = colors[number % colors.size]
                val light = 0.55f + 0.45f * sin(t * 2.2f + number * 2f * PI.toFloat() / 3f)
                val bulb = point(n, (k + 0.5f) / 4f) + Offset(0f, 4.dp.toPx())
                drawCircle(color.copy(alpha = 0.22f * light), 6.5.dp.toPx(), bulb)
                drawCircle(color.copy(alpha = 0.45f + 0.55f * light), 3.dp.toPx(), bulb)
            }
        }
    }
    Text(text, color = Color(0xFFFFE082), fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
}

/** Шапка Деда Мороза на круглой кнопке. Нажатиям не мешает: это только рисунок. */
@Composable
internal fun HolidayHat() {
    if (remember { holidayText(Calendar.getInstance()) } == null) return
    Canvas(Modifier.fillMaxSize()) {
        val k = size.width / 260f // место кнопки 260 dp, сама кнопка: центр 130, радиус 70
        rotate(-12f, Offset(130f * k, 130f * k)) {
            val cap = Path().apply {
                moveTo(88f * k, 82f * k)
                cubicTo(92f * k, 44f * k, 112f * k, 14f * k, 140f * k, 13f * k)
                cubicTo(168f * k, 12f * k, 192f * k, 30f * k, 200f * k, 58f * k)
                cubicTo(188f * k, 46f * k, 176f * k, 42f * k, 164f * k, 45f * k)
                cubicTo(169f * k, 56f * k, 171f * k, 68f * k, 172f * k, 82f * k)
                cubicTo(150f * k, 62f * k, 110f * k, 62f * k, 88f * k, 82f * k)
                close()
            }
            drawPath(cap, Color(0xFFE53935))
            val fold = Path().apply {
                moveTo(164f * k, 45f * k)
                cubicTo(152f * k, 40f * k, 140f * k, 40f * k, 130f * k, 46f * k)
                cubicTo(144f * k, 45f * k, 158f * k, 56f * k, 172f * k, 82f * k)
                cubicTo(171f * k, 68f * k, 169f * k, 56f * k, 164f * k, 45f * k)
                close()
            }
            drawPath(fold, Color(0xFFB71C1C))
            // опушка из пушистых кружков лежит по краю кнопки
            for (layer in 0..1) {
                for (i in -5..5) {
                    val a = (-90f + i * 8.6f) * PI.toFloat() / 180f
                    val fluff = Offset((130f + 63f * cos(a)) * k, (130f + 63f * sin(a) + 1.5f - layer * 1.5f) * k)
                    drawCircle(if (layer == 0) Color(0xFFCFD8DC) else Color.White, (if (i % 2 == 0) 10f else 9f) * k, fluff)
                }
            }
            drawCircle(Color(0xFFCFD8DC), 10.5f * k, Offset(201f * k, 62.5f * k))
            drawCircle(Color.White, 10f * k, Offset(200f * k, 61f * k))
        }
    }
}
""")
vless_tls(ui + "Components.kt", "radius = 900f,\n                ),\n            ),\n        content = content,\n    )\n",
          "radius = 900f,\n                ),\n            ),\n    ) {\n        Snow()\n        content()\n    }\n")
vless_tls(home_kt, "        if (announcement.isNotBlank()) {\n", "        HolidayBanner()\n        if (announcement.isNotBlank()) {\n")
vless_tls(home_kt, "    }\n}\n\n@Composable\nprivate fun MiniStat(", "        HolidayHat()\n    }\n}\n\n@Composable\nprivate fun MiniStat(")
print("OK: new year")

# вверху справа кнопка «Обновить по Wi-Fi»: новые настройки серверов и новая версия приложения
app_kt = "app/src/main/java/com/payloadtunnel/App.kt"
vless_tls(app_kt, "                configs.refresh(api, id)\n", "                configs.refresh(api, id)\n                configsFresh = true\n")
vless_tls(app_kt, "    suspend fun refresh(): String? {\n", "    suspend fun refresh(): String? {\n        configsFresh = false\n")
vless_tls(app_kt, "    /** Registers this device (gets/keeps its time) and loads configs.",
          "    /** Последнее обновление правда получило настройки, а не оставило сохранённые. */\n"
          "    @Volatile var configsFresh = false\n\n"
          "    /** Registers this device (gets/keeps its time) and loads configs.")
vless_tls(ui + "MainActivity.kt", "scope.launch { done(Graph.refresh()) }",
          "scope.launch { done(Graph.refresh()); updateCheckedAt = 0L; checkUpdate() }")
with open(home_kt, encoding="utf-8") as f:
    text = f.read()
start = text.index('            val spin = rememberInfiniteTransition(label = "r")')
end = text.index("        HolidayBanner()\n")
text = text[:start] + """            Box(Modifier.width(88.dp), contentAlignment = Alignment.CenterEnd) {
                WifiUpdateButton(refreshing) {
                    if (refreshing) return@WifiUpdateButton
                    if (!onWifi(context)) {
                        Toast.makeText(context, "Подключитесь к Wi-Fi и нажмите снова", Toast.LENGTH_LONG).show()
                        return@WifiUpdateButton
                    }
                    refreshing = true
                    val before = selected?.copy(paidUntil = "")
                    onRefresh { err ->
                        refreshing = false
                        val after = Graph.configs.selected()?.copy(paidUntil = "")
                        val message = when {
                            err != null -> err
                            !Graph.configsFresh -> "Панель не ответила. Попробуйте ещё раз"
                            active && before != after -> "Настройки обновлены. Отключите и снова включите VPN"
                            else -> "Настройки обновлены"
                        }
                        Toast.makeText(context, message, Toast.LENGTH_LONG).show()
                    }
                }
            }
        }

""" + text[end:]
menu = '            CircleIconButton(Icons.Outlined.Menu, "Account", onOpenAccount)\n'
assert text.count(menu) == 1
text = text.replace(menu, "            Box(Modifier.width(88.dp)) {\n    " + menu + "            }\n")
text += """
/** Телефон подключён к Wi-Fi (сам VPN за Wi-Fi не считается). */
private fun onWifi(context: android.content.Context): Boolean {
    val manager = context.getSystemService(android.content.Context.CONNECTIVITY_SERVICE) as android.net.ConnectivityManager
    @Suppress("DEPRECATION")
    return manager.allNetworks.any { network ->
        val c = manager.getNetworkCapabilities(network)
        c != null && c.hasTransport(android.net.NetworkCapabilities.TRANSPORT_WIFI) &&
            c.hasCapability(android.net.NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
    }
}

@Composable
private fun WifiUpdateButton(busy: Boolean, onClick: () -> Unit) {
    val shape = RoundedCornerShape(22.dp)
    Row(
        Modifier.height(44.dp).clip(shape).background(Color.White.copy(alpha = 0.04f))
            .border(1.dp, Color.White.copy(alpha = 0.14f), shape)
            .clickable { onClick() }.padding(horizontal = 9.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Icons.Outlined.Wifi, null, tint = Lime, modifier = Modifier.size(16.dp))
        Spacer(Modifier.width(4.dp))
        Text(
            if (busy) "Обновляю\\nждите…" else "Обновить\\nпо Wi-Fi",
            color = TextPrimary, fontSize = 10.sp, letterSpacing = 0.sp, lineHeight = 12.sp, maxLines = 2, softWrap = false,
        )
    }
}
"""
with open(home_kt, "w", encoding="utf-8") as f:
    f.write(text)
print("OK: wifi update")

# нижнее меню: кнопка группы в Телеграме
nav_kt = ui + "Nav.kt"
vless_tls(nav_kt, "import androidx.compose.material.icons.automirrored.outlined.ReceiptLong\n",
          "import androidx.compose.material.icons.automirrored.outlined.ReceiptLong\n"
          "import androidx.compose.material.icons.automirrored.outlined.Send\n")
vless_tls(nav_kt, "import androidx.compose.foundation.layout.padding\n",
          "import androidx.compose.foundation.layout.offset\nimport androidx.compose.foundation.layout.padding\n")
vless_tls(nav_kt, "padding(horizontal = 22.dp, vertical = 4.dp)", "padding(horizontal = 12.dp, vertical = 4.dp)")
vless_tls(nav_kt, "fontSize = 11.sp)\n                }\n            }\n",
          "fontSize = 11.sp)\n                }\n            }\n            TelegramItem()\n")
with open(nav_kt, "a", encoding="utf-8") as f:
    f.write("""
@Composable
private fun TelegramItem() {
    val context = androidx.compose.ui.platform.LocalContext.current
    val saved = remember { context.getSharedPreferences("telegram", android.content.Context.MODE_PRIVATE) }
    var fresh by remember { mutableStateOf(saved.getInt("count", 0)) }
    // раз в минуту, пока приложение на экране, спрашивает у панели число новых сообщений владельца
    androidx.compose.runtime.LaunchedEffect(Unit) {
        val activity = context as? androidx.activity.ComponentActivity
        var next = 0L
        while (true) {
            val now = android.os.SystemClock.elapsedRealtime()
            val visible = activity == null || activity.lifecycle.currentState.isAtLeast(androidx.lifecycle.Lifecycle.State.STARTED)
            if (visible && now >= next) {
                val seen = saved.getLong("seen", -1L)
                val news = runCatching { com.payloadtunnel.Graph.api.news(com.payloadtunnel.Graph.session.deviceId, seen) }.getOrNull()
                if (news != null && saved.getLong("seen", -1L) == seen) {
                    val (last, count) = news
                    val edit = saved.edit().putLong("last", last).putInt("count", count)
                    // первый запуск: старые сообщения новыми не считаются
                    if (seen < 0 || seen > last) edit.putLong("seen", last)
                    edit.apply()
                    fresh = count
                }
                next = now + if (news != null) 60_000L else 10_000L
            }
            kotlinx.coroutines.delay(1000)
        }
    }
    Column(
        Modifier.clip(RoundedCornerShape(14.dp)).clickable {
            val link = android.content.Intent(
                android.content.Intent.ACTION_VIEW,
                android.net.Uri.parse("https://t.me/+tytO9hprEDwzZmVi"),
            )
            if (runCatching { context.startActivity(link) }.isFailure) {
                android.widget.Toast.makeText(context, "Не удалось открыть Телеграм", android.widget.Toast.LENGTH_LONG).show()
            } else {
                saved.edit().putLong("seen", saved.getLong("last", -1L)).putInt("count", 0).apply()
                fresh = 0
            }
        }.padding(horizontal = 12.dp, vertical = 4.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(Modifier.size(32.dp), contentAlignment = Alignment.Center) {
            Icon(Icons.AutoMirrored.Outlined.Send, "Телеграм", tint = TextSecondary, modifier = Modifier.size(20.dp))
            if (fresh > 0) {
                Text(
                    if (fresh > 99) "99+" else fresh.toString(), color = Color.White, fontSize = 10.sp,
                    lineHeight = 14.sp,
                    modifier = Modifier.align(Alignment.TopEnd).offset(x = 7.dp, y = (-2).dp).clip(RoundedCornerShape(8.dp))
                        .background(Color(0xFFE53935)).padding(horizontal = 5.dp, vertical = 1.dp),
                )
            }
        }
        Spacer(Modifier.height(2.dp))
        Text("Телеграм", color = TextSecondary, fontSize = 11.sp)
    }
}
""")
# число новых сообщений группы: через VPN, если он включён, иначе напрямую
vless_tls(str(CORE / "net/ApiClient.kt"), "    suspend fun adReward(", r"""    /** Номер последнего сообщения и сколько их после after. */
    suspend fun news(key: String, after: Long): Pair<Long, Int> = withContext(Dispatchers.IO) {
        val state = com.payloadtunnel.core.TunnelStatus.state.value
        val routes = buildList {
            if (state.status == com.payloadtunnel.core.Status.CONNECTED && state.socksPort > 0) {
                add(java.net.Proxy(java.net.Proxy.Type.SOCKS, java.net.InetSocketAddress("127.0.0.1", state.socksPort)))
            }
            add(java.net.Proxy.NO_PROXY)
        }
        var failure: Exception = IOException("no route")
        for (route in routes) {
            try {
                val conn = URL("$baseUrl/api/v1/news?after=$after").openConnection(route) as HttpURLConnection
                try {
                    conn.connectTimeout = 10_000
                    conn.readTimeout = 10_000
                    conn.useCaches = false
                    conn.setRequestProperty("X-Api-Key", key)
                    if (conn is HttpsURLConnection && pin.isNotBlank()) {
                        conn.connect()
                        verifyPin(conn)
                    }
                    if (conn.responseCode != 200) throw IOException("http ${conn.responseCode}")
                    val o = JSONObject(conn.inputStream.bufferedReader().use { it.readText() })
                    return@withContext o.getLong("last") to o.getInt("count")
                } finally {
                    conn.disconnect()
                }
            } catch (e: Exception) {
                failure = e
            }
        }
        throw failure
    }

    suspend fun adReward(""")
print("OK: telegram")
# русский язык (технические строки в журнале остаются на английском)
RU = {
    "ui/MainActivity.kt": {
        "VPN permission is required to connect.": "Чтобы подключиться, разрешите VPN.",
        "VPN permission denied": "Нет разрешения на VPN",
        "Can't reach the server.": "Нет связи с сервером.",
    },
    "ui/GateScreens.kt": {
        "Loading servers…": "Загрузка серверов…", "Access blocked": "Доступ заблокирован",
        "Can't reach the server": "Нет связи с сервером", "Retry": "Повторить",
    },
    "ui/AccountScreen.kt": {
        "Account": "Меню", "Back": "Назад", "Share connection": "Раздать VPN",
        "Let a PC on the same hotspot/Wi-Fi use this tunnel": "Для компьютера или телефона в той же сети Wi-Fi",
        "On your PC set an HTTP or SOCKS5 proxy to:": "На другом устройстве укажите прокси HTTP или SOCKS5:",
        "Copied": "Скопировано", "Copy": "Копировать",
        "Connect the VPN, then share starts automatically. Your PC must be on this phone's hotspot or the same Wi-Fi.":
            "Подключите VPN, и раздача включится сама. Другое устройство должно быть в точке доступа этого телефона или в той же сети Wi-Fi.",
        "Refresh servers": "Обновить серверы", "Fetch the latest server list": "Загрузить свежий список",
        "Servers updated": "Серверы обновлены", "Your ID": "Ваш ID", "ID copied": "ID скопирован",
        "Send this ID to the admin to get access.": "Отправьте этот ID администратору, чтобы получить доступ.",
    },
    "ui/HomeScreen.kt": {
        "Account": "Меню", "Refresh servers": "Обновить серверы", "Servers updated": "Серверы обновлены",
        "Sharing · PC proxy ${share.address}:${share.port}": "Раздача · прокси ${share.address}:${share.port}",
        "Download": "Загрузка", "Upload": "Отдача",
        "Disconnect": "Отключить", "Stopping…": "Отключение…", "Cancel": "Отмена", "Connect": "Подключить",
    },
    "ui/LogScreen.kt": {
        "Logs": "Журнал", "Copy log": "Копировать журнал", "Log copied": "Журнал скопирован",
        "Clear log": "Очистить журнал", "No log entries yet": "Записей пока нет",
    },
    "ui/Nav.kt": {"Speed": "Скорость", "Logs": "Журнал"},
    "ui/Pickers.kt": {
        "SSH · direct": "SSH · напрямую", "Search config name": "Поиск по названию", "Nothing found": "Ничего не найдено",
        "No server": "Нет сервера", "Server": "Сервер", "${entry!!.size} configs": "Вариантов: ${entry!!.size}",
        "Tap to add one": "Нажмите, чтобы выбрать", "Config": "Настройка", "Choose server": "Выберите сервер",
        "Servers": "Серверы", "${e.size} configs": "Вариантов: ${e.size}",
        "Recommended": "Рекомендуем", "All configs": "Все настройки", "Configs": "Настройки",
    },
    "ui/SpeedScreen.kt": {
        "Speed Test": "Скорость", "Back": "Назад", "About": "Справка", "Ping - ": "Пинг - ",
        "${state.pingMs}ms": "${state.pingMs} мс", "Not connected": "Не подключено", "Total - ": "Всего - ",
        "Download": "Загрузка", "Upload": "Отдача", "Peak": "Максимум", "Last 40 seconds": "Последние 40 секунд",
        "Live speed": "Скорость сейчас",
        "The gauge shows the live download speed of all traffic in the tunnel. ":
            "Прибор показывает текущую скорость загрузки через VPN. ",
        "Ping is the time to open a connection through your SSH server.": "Пинг: время открытия соединения через ваш сервер.",
        "%.2f Mbps": "%.2f Мбит/с", "%.0f Kbps": "%.0f Кбит/с",
    },
    "core/TunnelStatus.kt": {
        "Disconnected": "Отключено", "Connecting": "Подключение", "Sending payload": "Отправка запроса",
        "Authenticating": "Вход на сервер", "Connected": "Подключено", "Reconnecting": "Переподключение",
        "Disconnecting": "Отключение", "Error": "Ошибка",
    },
    "vpn/TunnelVpnService.kt": {
        "No server selected": "Сервер не выбран", "Connecting to ${p.name}…": "Подключение к ${p.name}…",
        "Connecting to ${p.group.ifBlank { p.name }}…": "Подключение к ${p.group.ifBlank { p.name }}…",
        "Connection lost, reconnecting…": "Связь потеряна, переподключение…", "Connection lost": "Связь потеряна",
        "Reconnecting in ${wait / 1000}s…": "Повтор через ${wait / 1000} с…",
        "Securing connection…": "Защищаем соединение…", "Authenticating…": "Вход на сервер…",
        "Connected": "Подключено", "Disconnected": "Отключено", "Access blocked.": "Доступ заблокирован.",
        "Stopped sharing": "Раздача остановлена",
        "Couldn't connect to this server. Try another one.": "Не удалось подключиться к серверу. Выберите другой.",
        "Couldn't sign in to this server. Try another one.": "Не удалось войти на сервер. Проверьте оплату или выберите другой.",
        "Couldn't connect. Check your internet or try another server.": "Не удалось подключиться. Проверьте интернет или выберите другой сервер.",
        "Connected · ↑ ${formatSpeed(upSpeed)} ↓ ${formatSpeed(downSpeed)} · ${formatBytes(up + down)}":
            "Подключено · ↑ ${formatSpeed(upSpeed)} ↓ ${formatSpeed(downSpeed)} · ${formatBytes(up + down)}",
    },
    "net/ApiClient.kt": {
        "Can't reach the server. Check your connection.": "Нет связи с сервером. Проверьте интернет.",
        "Request failed": "Ошибка запроса", "Access denied.": "Доступ запрещён.",
        "Too many requests, try again shortly.": "Слишком много запросов, подождите немного.",
        "Server error ($status).": "Ошибка сервера ($status).",
        "Secure connection failed.": "Ошибка защищённого соединения.",
        "Secure connection check failed.": "Проверка защиты не пройдена.",
    },
    "security/SecurityGuard.kt": {
        "This copy of the app has been modified or re-signed. Install the official version.": "Приложение изменено. Установите официальную версию.",
        "This device appears to be rooted. For your safety the VPN is disabled here.": "На телефоне есть root. VPN отключён для безопасности.",
        "A traffic-capture app ($captureApp) is installed. Remove it to continue.": "Установлено приложение перехвата трафика ($captureApp). Удалите его.",
        "A network proxy / capture tool is active. Turn it off to continue.": "Включён прокси или перехват трафика. Отключите его.",
        "A debugger is attached. Close it to continue.": "Подключён отладчик. Закройте его.",
    },
}
for file, table in RU.items():
    path = "app/src/main/java/com/payloadtunnel/" + file
    with open(path, encoding="utf-8") as f:
        text = f.read()
    for en, ru in table.items():
        if '"' + en + '"' in text:
            text = text.replace('"' + en + '"', '"' + ru + '"')
        else:
            print("ПРОПУСК:", file, en)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
strings = "app/src/main/res/values/strings.xml"
vless_tls(strings, ">VPN status<", ">Состояние VPN<")
vless_tls(strings, ">Disconnect<", ">Отключить<")
print("OK: russian")
# исправление редкого сбоя при остановке раздачи (соединение закрылось, пока перебирали список)
vless_tls("app/src/main/java/com/payloadtunnel/core/Socks5Server.kt",
          "clients.toList().forEach", "java.util.ArrayList(clients).forEach")
print("OK: share stop")
# окошко «Настройка» показывать, только если у сервера несколько вариантов
vless_tls(ui + "Pickers.kt",
          "if (selected != null) {\n            SelectorField(",
          "if (selected != null && (entry?.size ?: 0) > 1) {\n            SelectorField(")
print("OK: one selector")
# не показывать клиенту, как он подключается (тип и адрес сервера)
pickers = ui + "Pickers.kt"
vless_tls(pickers, 'fun detail(p: Profile) = if (hideDetails) "" else p.mode.shortDescription() + " · " + p.sshHost',
                   'fun detail(@Suppress("UNUSED_PARAMETER") p: Profile) = ""')
vless_tls(pickers, 'selected?.mode?.shortDescription() ?: "Нажмите, чтобы выбрать"',
                   'if (selected != null) "" else "Нажмите, чтобы выбрать"')
vless_tls(pickers, 'else if (hideDetails) "" else first.mode.shortDescription(),', 'else "",')
vless_tls(pickers, "Text(subtitle, color = TextSecondary, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)\n                }\n                Icon(Icons.Filled.KeyboardArrowDown",
                   "if (subtitle.isNotEmpty()) Text(subtitle, color = TextSecondary, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)\n                }\n                Icon(Icons.Filled.KeyboardArrowDown")
print("OK: hide details")
# звонки (UDP): SSH через UDPGW сервера, VLESS своими средствами
(CORE / "core/Udp.kt").write_text(r'''package com.payloadtunnel.core

import java.io.DataInputStream
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

/** One UDP destination carried through the tunnel. */
interface UdpFlow {
    fun send(data: ByteArray)
    fun close()
}

private fun ipv4(host: String): ByteArray? {
    val p = host.split('.')
    if (p.size != 4) return null
    val n = p.map { it.toIntOrNull() ?: return null }
    if (n.any { it !in 0..255 }) return null
    return ByteArray(4) { n[it].toByte() }
}

/** Client of badvpn-udpgw, reached through a TCP channel to the server's own loopback. */
class UdpGw(
    private val open: (Int) -> StreamChannel,
    private val resolve: (String) -> ByteArray?,
    private val ports: List<Int> = listOf(7300, 7200, 7100).shuffled(),
    private val keepAliveMs: Long = 10_000,
    private val idleCloseMs: Long = 120_000,
) {
    private inner class Flow(val id: Int, val host: String, val port: Int, val onData: (ByteArray) -> Unit) : UdpFlow {
        @Volatile var address: ByteArray? = ipv4(host)
        var fresh = true
        @Volatile var used = System.currentTimeMillis()
        override fun send(data: ByteArray) = enqueue(this, data)
        override fun close() { synchronized(lock) { if (flows[id] === this) flows.remove(id) } }
    }

    private class Link(val channel: StreamChannel) {
        @Volatile var dead = false
        fun close() { dead = true; runCatching { channel.close() } }
    }

    private val lock = Any()
    private val flows = HashMap<Int, Flow>()
    private val queue = LinkedBlockingQueue<ByteArray>(512)
    private var nextId = 0
    private var writer: Thread? = null
    @Volatile private var link: Link? = null
    @Volatile private var closed = false
    @Volatile private var retryAfter = 0L
    @Volatile private var lastUsed = 0L

    fun flow(host: String, port: Int, onData: (ByteArray) -> Unit): UdpFlow? {
        val flow = synchronized(lock) {
            if (closed || host.contains(':')) return null
            if (flows.size >= MAX_FLOWS) flows.values.minByOrNull { it.used }?.let { flows.remove(it.id) }
            do { nextId = nextId % 60_000 + 1 } while (flows.containsKey(nextId))
            Flow(nextId, host, port, onData).also { flows[nextId] = it }
        }
        if (flow.address == null) thread(isDaemon = true, name = "udp-resolve") {
            flow.address = resolve(host)
        }
        return flow
    }

    private fun enqueue(f: Flow, data: ByteArray) {
        val addr = f.address ?: return // still resolving: UDP may lose packets
        if (closed || data.size > 60_000) return
        val now = System.currentTimeMillis()
        f.used = now
        lastUsed = now
        synchronized(lock) {
            val len = 9 + data.size
            val out = ByteArray(2 + len)
            out[0] = len.toByte(); out[1] = (len shr 8).toByte()
            out[2] = if (f.fresh) REBIND else 0
            out[3] = f.id.toByte(); out[4] = (f.id shr 8).toByte()
            addr.copyInto(out, 5)
            out[9] = (f.port shr 8).toByte(); out[10] = f.port.toByte()
            data.copyInto(out, 11)
            if (queue.offer(out)) f.fresh = false
            if (writer == null && now >= retryAfter) writer = thread(isDaemon = true, name = "udpgw") { run() }
        }
    }

    private fun connect(): Link? {
        for (p in ports) {
            if (closed) return null
            val ch = runCatching { open(p) }.getOrNull() ?: continue
            AppLog.ok("UDP (calls) works through UDPGW port $p")
            return Link(ch)
        }
        AppLog.w("Server has no UDPGW: UDP (calls) is not available")
        return null
    }

    private fun run() {
        var current: Link? = null
        try {
            val l = connect()
            if (l == null) {
                retryAfter = System.currentTimeMillis() + 15_000
                queue.clear()
                return
            }
            current = l
            link = l
            thread(isDaemon = true, name = "udpgw-read") { read(l) }
            val out = l.channel.output
            while (!closed && !l.dead) {
                val packet = queue.poll(keepAliveMs, TimeUnit.MILLISECONDS)
                if (packet == null && System.currentTimeMillis() - lastUsed > idleCloseMs) break
                out.write(packet ?: KEEPALIVE)
                out.flush()
                if (packet != null) TunnelStatus.bytesUp.addAndGet(packet.size.toLong())
            }
        } catch (_: Exception) {
        } finally {
            current?.close()
            synchronized(lock) { writer = null; link = null }
        }
    }

    private fun read(l: Link) {
        try {
            val input = DataInputStream(l.channel.input)
            while (!l.dead && !closed) {
                val len = input.readUnsignedByte() or (input.readUnsignedByte() shl 8)
                val p = ByteArray(len).also { input.readFully(it) }
                if (len < 3) continue
                val flags = p[0].toInt()
                if (flags and 1 != 0) continue // keepalive
                val start = 3 + if (flags and 8 != 0) 18 else 6
                if (len < start) continue
                val id = (p[1].toInt() and 0xff) or ((p[2].toInt() and 0xff) shl 8)
                val f = synchronized(lock) { flows[id] } ?: continue
                f.used = System.currentTimeMillis()
                lastUsed = f.used
                TunnelStatus.bytesDown.addAndGet(len.toLong())
                f.onData(p.copyOfRange(start, len))
            }
        } catch (_: Exception) {
        } finally {
            l.close()
        }
    }

    fun close() {
        closed = true
        link?.close()
        synchronized(lock) { flows.clear(); writer?.interrupt() }
        queue.clear()
    }

    private companion object {
        const val MAX_FLOWS = 200
        const val REBIND: Byte = 2
        val KEEPALIVE = byteArrayOf(3, 0, 1, 0, 0)
    }
}

/** UDP over VLESS: a connection of its own per destination, packets prefixed with their length. */
class VlessUdpFlow(
    private val connect: () -> StreamChannel,
    private val onData: (ByteArray) -> Unit,
) : UdpFlow {
    private val queue = LinkedBlockingQueue<ByteArray>(256)
    @Volatile private var closed = false
    @Volatile private var channel: StreamChannel? = null
    private val writer = thread(isDaemon = true, name = "vless-udp") { run() }

    override fun send(data: ByteArray) {
        if (!closed && data.size <= 65_535) queue.offer(data)
    }

    private fun run() {
        try {
            val ch = connect()
            channel = ch
            if (closed) return
            thread(isDaemon = true, name = "vless-udp-read") { read(ch) }
            while (!closed) {
                val d = queue.take()
                ch.output.write(byteArrayOf((d.size shr 8).toByte(), d.size.toByte()) + d)
                ch.output.flush()
                TunnelStatus.bytesUp.addAndGet(d.size.toLong())
            }
        } catch (_: Exception) {
        } finally {
            closed = true
            runCatching { channel?.close() }
        }
    }

    private fun read(ch: StreamChannel) {
        try {
            val input = DataInputStream(ch.input)
            while (!closed) {
                val d = ByteArray(input.readUnsignedShort()).also { input.readFully(it) }
                TunnelStatus.bytesDown.addAndGet(d.size.toLong())
                onData(d)
            }
        } catch (_: Exception) {
        } finally {
            close()
        }
    }

    override fun close() {
        closed = true
        writer.interrupt()
        runCatching { channel?.close() }
    }
}

/** First IPv4 address of [name], asked over DNS-over-TCP through the tunnel. */
fun resolveThroughTunnel(up: Upstream, name: String): ByteArray? {
    var ch: StreamChannel? = null
    return try {
        val q = java.io.ByteArrayOutputStream()
        q.write(byteArrayOf(0x4b, 0x1d, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0))
        for (label in name.trimEnd('.').split('.')) {
            val b = label.toByteArray(Charsets.US_ASCII)
            q.write(b.size); q.write(b)
        }
        q.write(byteArrayOf(0, 0, 1, 0, 1))
        val query = q.toByteArray()
        ch = up.open("1.1.1.1", 53, 10_000)
        ch.output.write(byteArrayOf((query.size shr 8).toByte(), query.size.toByte()) + query)
        ch.output.flush()
        val din = DataInputStream(ch.input)
        val a = ByteArray(din.readUnsignedShort()).also { din.readFully(it) }
        firstA(a, query.size)
    } catch (_: Exception) {
        null
    } finally {
        runCatching { ch?.close() }
    }
}

private fun firstA(a: ByteArray, answersAt: Int): ByteArray? {
    fun u16(i: Int) = ((a[i].toInt() and 0xff) shl 8) or (a[i + 1].toInt() and 0xff)
    var i = answersAt
    repeat(u16(6)) {
        while (true) {
            val n = a[i].toInt() and 0xff
            if (n >= 0xc0) { i += 2; break }
            i += 1 + n
            if (n == 0) break
        }
        val type = u16(i)
        val size = u16(i + 8)
        i += 10
        if (type == 1 && size == 4) return a.copyOfRange(i, i + 4)
        i += size
    }
    return null
}
''', encoding="utf-8")

after(CORE / "core/Upstream.kt", "fun open(host: String, port: Int, timeoutMs: Int = 15_000): StreamChannel", "\n    fun openUdp(host: String, port: Int, onData: (ByteArray) -> Unit): UdpFlow? = null")

after(SSHK, "override fun open(host: String, port: Int, timeoutMs: Int): StreamChannel = openDirect(host, port, timeoutMs)", """

    private val udpgw = UdpGw({ openDirect("127.0.0.1", it, 8_000) }, { resolveThroughTunnel(this, it) })

    override fun openUdp(host: String, port: Int, onData: (ByteArray) -> Unit): UdpFlow? = udpgw.flow(host, port, onData)""")
after(SSHK, "override fun close() {", "\n        udpgw.close()")

VLESS = CORE / "core/VlessUpstream.kt"
after(VLESS, "override val description: String get() = \"VLESS ${profile.sshHost}:${profile.sshPort}\"", """

    override fun openUdp(host: String, port: Int, onData: (ByteArray) -> Unit): UdpFlow? {
        if (closed) return null
        return VlessUdpFlow({
            val ws = connectWebSocket(15_000)
            ws.output.write(requestHeader(host, port, 2))
            VlessChannel(ws)
        }, onData)
    }""")
edit(VLESS, r"private fun requestHeader\(host: String, port: Int\): ByteArray", "private fun requestHeader(host: String, port: Int, command: Int = 1): ByteArray")
edit(VLESS, r"out\.write\(1\)\n        out\.write\(port shr 8\)", "out.write(command)\n        out.write(port shr 8)")

SOCKS = CORE / "core/Socks5Server.kt"
after(SOCKS, "private fun udpLoop(udp: DatagramSocket) {", "\n        val flows = LinkedHashMap<String, UdpFlow>(16, 0.75f, true)")
edit(SOCKS, r"if \(port != 53\) \{\n                if \(udpDropWarned.*?continue\n            \}", """if (port != 53) {
                // 443 (QUIC) stays dropped: apps then use TCP, which is faster through a tunnel
                if (port == 443 || isLocalTunAddress(host)) continue
                val key = "$host:$port"
                var flow = flows[key]
                if (flow == null) {
                    val head = data.copyOfRange(0, headerLen)
                    flow = ssh.openUdp(host, port) { answer ->
                        val out = head + answer
                        runCatching { udp.send(DatagramPacket(out, out.size, sender)) }
                    } ?: continue
                    if (flows.size >= 64) flows.remove(flows.keys.first())?.close()
                    flows[key] = flow
                }
                flow.send(data.copyOfRange(headerLen, data.size))
                continue
            }""")
edit(SOCKS, r"\n            \} catch \(_: Exception\) \{\n            \}\n        \}\n    \}\n\n    private fun dnsOverTcp", """
            } catch (_: Exception) {
            }
        }
        flows.values.forEach { it.close() }
    }

    private fun dnsOverTcp""")
print("OK: UDP calls")

# своё внутреннее имя приложения вместо имени шаблона. Для Android это отдельная программа:
# после выпуска клиентам менять его нельзя, иначе каждому придётся ставить приложение заново
edit(Path("app/build.gradle.kts"), r'applicationId = "com\.payloadtunnel"', 'applicationId = "com.krancardinalcommerce.freeternet"')
print("OK: own application id")

# сообщение о новой версии: номер объявляется в freeternet-version.txt в корне репозитория.
# version.txt остаётся старому приложению (com.payloadtunnel): обновиться до нового само оно не может
vless_tls(ui + "MainActivity.kt",
          "if (compromised()) killApp()\n",
          "if (compromised()) killApp()\n        checkUpdate()\n")
# рекламы в приложении нет, разрешение на рекламный ID не нужно
edit(MAIN / "AndroidManifest.xml", r'[ \t]*<!-- Advertising ID[^\n]*\n[ \t]*<uses-permission android:name="com\.google\.android\.gms\.permission\.AD_ID" />\n', "")
vless_tls(ui + "MainActivity.kt",
          "    private fun compromised(): Boolean",
          r'''    private var updateCheckedAt = 0L
    private var updateDialog: android.app.AlertDialog? = null

    private fun checkUpdate() {
        val now = android.os.SystemClock.elapsedRealtime()
        if (updateCheckedAt != 0L && now - updateCheckedAt < 30 * 60_000L) return
        updateCheckedAt = now
        kotlin.concurrent.thread(isDaemon = true) {
            val latest = runCatching {
                val c = java.net.URL("https://raw.githubusercontent.com/kran1981/Test-tunnel/main/freeternet-version.txt")
                    .openConnection() as java.net.HttpURLConnection
                c.connectTimeout = 10_000
                c.readTimeout = 10_000
                c.useCaches = false
                try {
                    if (c.responseCode != 200) null
                    else c.inputStream.bufferedReader().use { it.readLine() }?.trim()?.substringAfterLast('.')?.toIntOrNull()
                } finally {
                    c.disconnect()
                }
            }.getOrNull() ?: return@thread
            if (latest > com.payloadtunnel.BuildConfig.VERSION_CODE) runOnUiThread { showUpdate(latest) }
        }
    }

    /** Новую версию скачивает браузер, устанавливает её сам человек. */
    private fun showUpdate(version: Int) {
        if (isFinishing || isDestroyed || updateDialog?.isShowing == true) return
        updateDialog = android.app.AlertDialog.Builder(this)
            .setTitle("Вышла новая версия")
            .setMessage(
                "1. Нажмите «Скачать».\n\n" +
                    "2. Подождите, пока файл загрузится, и нажмите «Открыть».\n" +
                    "Не видно «Открыть»? Найдите на телефоне программу «Мои файлы» или «Файлы», откройте папку «Загрузки» (Download) " +
                    "и нажмите на файл Freeternet-v1.0.$version.\n\n" +
                    "3. Нажмите «Обновить».\n\n" +
                    "Если телефон спросит разрешение на установку, включите его и вернитесь назад. " +
                    "Старую программу не удаляйте.",
            )
            .setPositiveButton("Скачать") { _, _ ->
                val link = "https://github.com/kran1981/Test-tunnel/releases/download/v1.0.$version/Freeternet-v1.0.$version.apk"
                val opened = runCatching {
                    startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(link)))
                }.isSuccess
                if (!opened) Toast.makeText(this, "Не удалось открыть браузер", Toast.LENGTH_LONG).show()
            }
            .setNegativeButton("Позже", null)
            .show()
    }

''' + "    private fun compromised(): Boolean")
print("OK: update notice")

# root, прокси, перехват: не молча закрывать приложение, а показать причину
main_kt = ui + "MainActivity.kt"
vless_tls(main_kt, "        if (compromised()) { killApp(); return }\n",
          "        blockReason()?.let { showBlocked(it); return }\n")
vless_tls(main_kt, "        if (compromised()) killApp()\n        checkUpdate()\n",
          "        blockReason()?.let { showBlocked(it); return }\n        checkUpdate()\n")
vless_tls(main_kt, "    private fun compromised(): Boolean = SecurityGuard.check(this).block() != null\n",
          """    private fun blockReason(): String? = SecurityGuard.check(this).block()

    private var blockShown = false

    /** Работать на таком телефоне нельзя: VPN выключается, на экране причина и кнопка «Закрыть». */
    private fun showBlocked(reason: String) {
        if (blockShown || isFinishing) return
        blockShown = true
        if (TunnelStatus.state.value.status.isActive) TunnelVpnService.disconnect(this)
        android.app.AlertDialog.Builder(this)
            .setTitle("Приложение не может работать")
            .setMessage(reason)
            .setCancelable(false)
            .setPositiveButton("Закрыть") { _, _ -> killApp() }
            .show()
    }
""")
vless_tls(str(CORE / "security/SecurityGuard.kt"), "На телефоне есть root. VPN отключён для безопасности.",
          "На телефоне есть root. С ним приложение не работает: root открывает доступ к вашим данным.")
vless_tls(str(CORE / "security/SecurityGuard.kt"), "Включён прокси или перехват трафика. Отключите его.",
          "В настройках сети включён прокси. Уберите его в настройках Wi-Fi или точки доступа (APN) и откройте приложение снова.")
print("OK: block reason")

# экран без доступа: одна кнопка отправляет ID боту в Телеграм, доступ проверяется сам
gate_kt = UI / "GateScreens.kt"
edit(gate_kt, r"@Composable\nfun BlockedScreen\(.*?(?=@Composable\nfun ErrorScreen\()", """@Composable
fun BlockedScreen(deviceId: String, reason: String?, onOpened: () -> Unit) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val code = deviceId.take(8)
    var answer by remember { mutableStateOf(reason) }
    val why = answer ?: reason ?: ""
    val title = when {
        why.startsWith("Доступ не открыт") -> "Доступ ещё не открыт"
        why.startsWith("Срок") -> "Срок доступа закончился"
        else -> "Доступ заблокирован"
    }
    // доступ открыли — экран сменится сам, перезапускать приложение не нужно
    androidx.compose.runtime.LaunchedEffect(Unit) {
        val activity = context as? androidx.activity.ComponentActivity
        while (true) {
            kotlinx.coroutines.delay(if (answer == null) 3_000 else 15_000)
            val visible = activity == null || activity.lifecycle.currentState.isAtLeast(androidx.lifecycle.Lifecycle.State.STARTED)
            if (visible) {
                // причину называет панель: доступ закончился при включённом VPN — экран её ещё не знает
                val check = runCatching { Graph.api.register(deviceId) }
                if (check.isSuccess) onOpened()
                else (check.exceptionOrNull() as? com.payloadtunnel.net.ApiException)?.let { if (it.code == "banned") answer = it.message }
            }
        }
    }
    fun copy() {
        val clipboard = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
        clipboard.setPrimaryClip(android.content.ClipData.newPlainText("ID", code))
    }
    AppBackground {
        Column(
            Modifier.fillMaxSize().padding(32.dp),
            horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center,
        ) {
            Logo(72)
            Spacer(Modifier.height(20.dp))
            Text(title, color = TextPrimary, fontSize = 22.sp, fontWeight = FontWeight.SemiBold, textAlign = TextAlign.Center)
            Spacer(Modifier.height(8.dp))
            Text("ID $code", color = TextSecondary, fontSize = 16.sp)
            Spacer(Modifier.height(24.dp))
            Text(
                "Нажмите кнопку. Откроется Телеграм, там внизу нажмите «СТАРТ». Больше ничего писать не нужно.",
                color = TextSecondary, fontSize = 14.sp, textAlign = TextAlign.Center,
            )
            Spacer(Modifier.height(16.dp))
            PrimaryButton(if (title.startsWith("Срок")) "Попросить продлить" else "Отправить ID", onClick = {
                copy()
                val link = android.content.Intent(
                    android.content.Intent.ACTION_VIEW,
                    android.net.Uri.parse("https://t.me/ApkFreeternet_bot?start=" + code),
                )
                if (runCatching { context.startActivity(link) }.isFailure) {
                    android.widget.Toast.makeText(context, "Телеграм не открылся. ID скопирован, отправьте его сами", android.widget.Toast.LENGTH_LONG).show()
                }
            })
            Spacer(Modifier.height(12.dp))
            Text(
                "Скопировать ID", color = Lime, fontSize = 15.sp,
                modifier = Modifier.clip(RoundedCornerShape(12.dp)).clickable {
                    copy()
                    android.widget.Toast.makeText(context, "ID скопирован", android.widget.Toast.LENGTH_SHORT).show()
                }.padding(horizontal = 16.dp, vertical = 10.dp),
            )
        }
    }
}

""")
vless_tls(str(gate_kt), "import androidx.compose.foundation.border\n", "import androidx.compose.foundation.border\nimport androidx.compose.foundation.clickable\n")
vless_tls(main_kt, "BlockedScreen(Graph.session.deviceId)", "BlockedScreen(Graph.session.deviceId, loadError) { attempt++ }")
print("OK: send id")

# ---- спрятать адрес панели и секрет: в APK лежат перемешанными, поиском не найти ----
NET = MAIN / "java/com/payloadtunnel/net"
gradle = Path("app/build.gradle.kts")
# Base64 в Gradle-скрипте доступен только через импорт сверху файла.
vless_tls(str(gradle), "import java.util.Properties\n", "import java.util.Properties\nimport java.util.Base64\n")
vless_tls(str(gradle),
          '        // Server + secrets come from CI (GitHub secrets) with local-dev defaults.\n'
          '        buildConfigField("String", "SERVER_URL", "\\"${System.getenv("SERVER_URL") ?: "http://216.158.234.252:8080"}\\"")\n'
          '        buildConfigField("String", "APP_SECRET", "\\"${System.getenv("APP_SECRET") ?: "change-me-shared-app-secret"}\\"")',
          '        // Адрес и секрет шифруются на сборке, чтобы их не было видно в готовом APK.\n'
          '        fun obf(v: String): String {\n'
          '            val k = intArrayOf(0x5b, 0x27, 0x9c, 0x41, 0x6e, 0xa3, 0x12, 0xd7, 0x88, 0x3f, 0xf1, 0x60, 0x2a, 0xb4, 0x05, 0xce, 0x74, 0x19, 0x93, 0xe8, 0x4d, 0xa0, 0x7b, 0x36)\n'
          '            val b = v.toByteArray(Charsets.UTF_8)\n'
          '            val out = ByteArray(b.size) { (b[it].toInt() xor k[it % k.size]).toByte() }\n'
          '            return Base64.getEncoder().encodeToString(out)\n'
          '        }\n'
          '        buildConfigField("String", "SERVER_URL", "\\"${obf(System.getenv("SERVER_URL") ?: "http://216.158.234.252:8080")}\\"")\n'
          '        buildConfigField("String", "APP_SECRET", "\\"${obf(System.getenv("APP_SECRET") ?: "change-me-shared-app-secret")}\\"")')

(NET / "Obf.kt").write_text("""package com.payloadtunnel.net

import com.payloadtunnel.BuildConfig
import java.util.Base64

/** Адрес панели и секрет хранятся в APK перемешанными; читаются только в работающем приложении. */
internal object Obf {
    private val k = intArrayOf(0x5b, 0x27, 0x9c, 0x41, 0x6e, 0xa3, 0x12, 0xd7, 0x88, 0x3f, 0xf1, 0x60, 0x2a, 0xb4, 0x05, 0xce, 0x74, 0x19, 0x93, 0xe8, 0x4d, 0xa0, 0x7b, 0x36)
    private fun un(s: String): String {
        if (s.isEmpty()) return s
        val b = Base64.getDecoder().decode(s)
        val out = ByteArray(b.size) { (b[it].toInt() xor k[it % k.size]).toByte() }
        return String(out, Charsets.UTF_8)
    }
    val serverUrl: String get() = un(BuildConfig.SERVER_URL)
    val appSecret: String get() = un(BuildConfig.APP_SECRET)
}
""", encoding="utf-8")

api = NET / "ApiClient.kt"
vless_tls(str(api), "private val baseUrl: String = BuildConfig.SERVER_URL.trimEnd('/'),",
          "private val baseUrl: String = Obf.serverUrl.trimEnd('/'),")
vless_tls(str(api), "ConfigCrypto.decrypt(BuildConfig.APP_SECRET, key, o.getString(\"enc\"))",
          "ConfigCrypto.decrypt(Obf.appSecret, key, o.getString(\"enc\"))")
print("OK: hide url+secret")

print("OK:", name)
