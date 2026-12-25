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
with open("app/proguard-rules.pro", "a", encoding="utf-8") as f:
    f.write("\n-dontwarn com.google.errorprone.annotations.**\n")
print("OK:", name)
