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
    val color = if (left <= 0) Failed else if (days < 3) Working else Lime
    val text = if (left <= 0) "Оплата закончилась" else "Осталось " + days + " дн. " + clock
    Row(
        Modifier.clip(CircleShape).background(Color.White.copy(alpha = 0.05f))
            .border(1.dp, color.copy(alpha = 0.4f), CircleShape).padding(horizontal = 14.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Icons.Filled.Timer, null, tint = color, modifier = Modifier.size(16.dp))
        Spacer(Modifier.width(8.dp))
        Text(text, color = TextPrimary, fontSize = 14.sp, fontWeight = FontWeight.Medium)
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
print("OK:", name)
