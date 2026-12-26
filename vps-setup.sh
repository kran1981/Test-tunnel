#!/bin/bash
# Подключает VPS к панели: ставит /usr/local/sbin/panel-vpn и ключ панели,
# которым можно выполнить только этот скрипт.
# Запуск: bash vps-setup.sh IP_ПАНЕЛИ ssh-ed25519 КЛЮЧ
set -eu
[ "$(id -u)" = 0 ] || { echo "Запусти от root"; exit 1; }
[ $# -ge 3 ] || { echo "Не хватает параметров: скопируй команду из панели целиком"; exit 1; }
command -v asv2 >/dev/null || { echo "На этом сервере нет asv2"; exit 1; }
ip="$1"; type="$2"; key="$3"
[[ $ip =~ ^[0-9.]+$ && $type == ssh-ed25519 && $key =~ ^[A-Za-z0-9+/=]+$ ]] || { echo "Неверные параметры"; exit 1; }

cat > /usr/local/sbin/panel-vpn <<'HELPER'
#!/bin/bash
# Единственное, что разрешено ключу панели: ping, stats, add, expire, lock, unlock, del, xadd, xopen, xlock, xdel.
set -u
set -f
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C HOME=/root
fail() { echo "PANEL_ERR $*"; exit 1; }
ok() { echo "PANEL_OK $*"; exit 0; }
read -r op user a1 a2 <<<"${SSH_ORIGINAL_COMMAND:-}"
[ "${op:-}" = ping ] && ok "связь есть"
if [ "${op:-}" = online ] || [ "${op:-}" = stats ]; then   # у кого сейчас открыт SSH-сеанс
    list=$(ps -eo uid=,user:64=,comm= | awk '$1 >= 1000 && $1 < 65000 && $3 ~ /^(sshd|dropbear)/ {print $2}' | sort -u | tr '\n' ' ')
    [ "$op" = online ] && ok "online $list"
    # нагрузка: процессор и память в процентах, сеть в Кбит/с за 2 секунды
    iface=$(awk '$2 == "00000000" {print $1; exit}' /proc/net/route)
    bytes() { awk -v i="$iface:" '{sub(/:/, ": ")} $1 == i {printf "%.0f %.0f", $2, $10}' /proc/net/dev; }
    read -r rx1 tx1 <<<"$(bytes)"; sleep 2; read -r rx2 tx2 <<<"$(bytes)"
    cpu=$(awk -v n="$(nproc)" '{printf "%.0f", $1 * 100 / n}' /proc/loadavg)
    mem=$(awk '/^MemTotal:/ {t=$2} /^MemAvailable:/ {a=$2} END {printf "%.0f", (t - a) * 100 / t}' /proc/meminfo)
    ok "stats $cpu $mem $(( (${rx2:-0} - ${rx1:-0}) * 8 / 2000 )) $(( (${tx2:-0} - ${tx1:-0}) * 8 / 2000 )) $list"
fi
[[ ${user:-} =~ ^[A-Za-z][A-Za-z0-9_-]{2,31}$ ]] || fail "плохой логин: латинские буквы и цифры, от 3 знаков"

vpnuser() {   # не даём трогать системные и админские учётки
    local uid
    uid=$(id -u "$user" 2>/dev/null) || fail "пользователя $user нет на VPS"
    (( uid >= 1000 && uid < 65000 )) || fail "$user — системная учётка"
    id -nG "$user" | tr ' ' '\n' | grep -qxE 'root|sudo|wheel|admin' && fail "$user — учётка администратора"
    return 0
}
# ---- VLESS (Xray) пользователи asv2 ----
UUID_RE='^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$'
xinfo() { asv2 detail-xray --user "$user" 2>/dev/null </dev/null | sed 's/\x1b\[[0-9;]*m//g'; }
xfield() { printf '%s\n' "$info" | sed -n "s/^ *$1 *: *\([^ ]*\).*/\1/p" | head -1; }
xload() {   # читает пользователя; 1 — такого нет
    info=$(xinfo); cur=$(xfield UUID); until=$(xfield Expired)
    [ -n "$cur" ] || return 1
    printf '%s\n' "$info" | grep -q '\[vless/' || fail "$user — не VLESS"
    return 0
}
xsetuuid() {
    asv2 change-uuid --user "$user" --uuid "$1" >/dev/null 2>&1 </dev/null
    xload && [ "${cur,,}" = "${1,,}" ] || fail "asv2 не сменил UUID"
}
xcreate() {   # $1 = дней
    asv2 add-vless --user "$user" --days "$1" --net ws >/dev/null 2>&1 </dev/null
    xload || fail "asv2 не создал VLESS-пользователя"
}

case "${op:-}" in
xadd)         # a1 = дней, на входе UUID (можно пусто)
    [[ ${a1:-} =~ ^[0-9]{1,4}$ ]] || fail "неверный срок"
    read -r want || true
    [[ -z ${want:-} || $want =~ $UUID_RE ]] || fail "неверный UUID"
    xload && fail "пользователь $user уже есть на VPS: сними галочку «Создать на VPS»"
    xcreate "$a1"
    [ -z "${want:-}" ] || xsetuuid "$want"
    ok "uuid $cur" ;;
xopen)        # a1 = дата отключения или «-», a2 = create/keep, на входе UUID
    read -r want || true
    [[ ${want:-} =~ $UUID_RE ]] || fail "неверный UUID"
    [[ ${a1:-} =~ ^([0-9]{4}-[0-9]{2}-[0-9]{2}|-)$ ]] || fail "неверная дата"
    if ! xload; then
        [ "${a2:-}" = create ] && [ "$a1" != - ] || fail "VLESS-пользователя $user нет на VPS"
        days=$(( ($(date -d "$a1" +%s) - $(date -d "$(date +%F)" +%s)) / 86400 ))
        (( days >= 1 )) || fail "дата уже прошла"
        xcreate "$days"
    fi
    if [ "$a1" != - ] && [[ $until < $a1 ]]; then
        base=$(date +%F); [[ $until > $base ]] && base=$until
        add=$(( ($(date -u -d "$a1" +%s) - $(date -u -d "$base" +%s)) / 86400 ))
        asv2 renew-xray --user "$user" --days "$add" >/dev/null 2>&1 </dev/null
        xload || fail "пользователь пропал после продления"
        [[ $until < $a1 ]] && fail "срок не продлился (на VPS до $until)"
    fi
    note="$user открыт, на VPS до $until"
    if [ "${cur,,}" != "${want,,}" ]; then xsetuuid "$want"; note="$note, UUID из панели восстановлен"; fi
    ok "$note" ;;
xlock)        # блокировка: подменяем UUID, пользователь в asv2 остаётся
    xload || ok "$user нет на VPS"
    [[ $cur == deadbeef-* ]] && ok "$user уже заблокирован"
    r=$(cat /proc/sys/kernel/random/uuid)
    xsetuuid "deadbeef-${r#*-}"
    ok "$user заблокирован" ;;
xdel)         # удаление насовсем
    [ -n "$(xinfo)" ] || fail "asv2 не ответил"
    xload || ok "$user уже нет"
    asv2 del-xray --user "$user" >/dev/null 2>&1 </dev/null
    xload && fail "asv2 не удалил $user"
    ok "$user удалён" ;;
esac

expiry() { getent shadow "$user" | cut -d: -f8; }
state() { passwd -S "$user" | awk '{print $2}'; }

case "${op:-}" in
add)
    [[ ${a1:-} =~ ^[0-9]{1,4}$ && ${a2:-} =~ ^[0-9]{1,3}$ ]] || fail "неверный срок или лимит"
    id "$user" >/dev/null 2>&1 && fail "пользователь $user уже есть на VPS: сними галочку «Создать на VPS»"
    read -r pw || true
    [[ ${pw:-} =~ ^[A-Za-z0-9]{4,64}$ ]] || fail "пароль: только латинские буквы и цифры, от 4 знаков"
    asv2 add-ssh --user "$user" --pass "$pw" --days "$a1" --limit "$a2" >/dev/null 2>&1 </dev/null
    id "$user" >/dev/null 2>&1 || fail "asv2 не создал пользователя"
    ok "создан $user" ;;
expire)       # a1 = дата отключения на VPS
    [[ ${a1:-} =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || fail "неверная дата"
    vpnuser
    secs=$(date -u -d "$a1" +%s) || fail "неверная дата"
    target=$(( secs / 86400 ))
    cur=$(expiry)
    if [[ $cur =~ ^[0-9]+$ ]] && (( target > cur )); then
        asv2 renew-ssh --user "$user" --days $(( target - cur )) >/dev/null 2>&1 </dev/null
    fi
    [ "$(expiry)" = "$target" ] || usermod -e "$a1" "$user"
    [ "$(expiry)" = "$target" ] || fail "срок не изменился"
    ok "$user действует до $a1" ;;
lock)
    vpnuser
    asv2 lock-ssh --user "$user" >/dev/null 2>&1 </dev/null
    [ "$(state)" = L ] || fail "не удалось заблокировать $user"
    ok "$user заблокирован" ;;
unlock)
    vpnuser
    [ "$(state)" = L ] && asv2 unlock-ssh --user "$user" >/dev/null 2>&1 </dev/null
    [ "$(state)" = L ] && fail "не удалось разблокировать $user"
    ok "$user разблокирован" ;;
del)          # удаление насовсем, открытые сеансы закрываются
    id "$user" >/dev/null 2>&1 || ok "$user уже нет"
    vpnuser
    uid=$(id -u "$user")
    same=$(getent passwd | awk -F: -v u="$uid" '$3 == u' | wc -l)
    asv2 del-ssh --user "$user" >/dev/null 2>&1 </dev/null
    id "$user" >/dev/null 2>&1 && fail "asv2 не удалил $user"
    [ "$same" = 1 ] && pkill -KILL -U "$uid"
    ok "$user удалён" ;;
*) fail "неизвестная команда" ;;
esac
HELPER
chown root:root /usr/local/sbin/panel-vpn
chmod 755 /usr/local/sbin/panel-vpn

mkdir -p /root/.ssh && chmod 700 /root/.ssh
f=/root/.ssh/authorized_keys
touch "$f"; cp "$f" "$f.before-panel"
{ grep -v ' freeternet-panel$' "$f.before-panel" || true
  echo "restrict,from=\"$ip\",command=\"/usr/local/sbin/panel-vpn\" $type $key freeternet-panel"
} > "$f"
chmod 600 "$f"
if sshd -T 2>/dev/null | grep -qx 'permitrootlogin no'; then
    echo "ВНИМАНИЕ: на сервере запрещён вход root, панель не подключится"
fi
echo "Готово: сервер подключён к панели"
