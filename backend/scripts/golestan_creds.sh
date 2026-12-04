#!/usr/bin/env bash
# ثبت کاربری وب‌سرویس گلستان در فایل محیط سرویس.
# رمز با read -s گرفته می‌شود تا در تاریخچهٔ شل یا فرایندها (ps) نیفتد.
#
# استفاده:  sudo bash backend/scripts/golestan_creds.sh
set -euo pipefail

TARGET=${TARGET:-/etc/university-scheduler.env}

read -rp "GOLESTAN_LOGIN (شمارهٔ کاربری وب‌سرویس گزارش‌ها): " LOGIN
read -rsp "GOLESTAN_PASS: " PASS
echo
read -rp "GOLESTAN_PROXY (خالی = بدون تغییر): " PROXY
read -rp "GOLESTAN_SEC_1131 (خالی = بدون تغییر): " SEC

touch "$TARGET"
chmod 600 "$TARGET"

python3 - "$TARGET" "$LOGIN" "$PASS" "$PROXY" "$SEC" <<'PY'
import pathlib
import sys

target, login, password, proxy, sec = sys.argv[1:6]
updates = {
    "GOLESTAN_LOGIN": login.strip(),
    "GOLESTAN_PASS": password,
    "GOLESTAN_PROXY": proxy.strip(),
    "GOLESTAN_SEC_1131": sec.strip(),
}
lines = pathlib.Path(target).read_text().splitlines()
out: list[str] = []
for line in lines:
    key = line.split("=", 1)[0]
    if key in updates:
        value = updates.pop(key)
        out.append(f"{key}={value}" if value else line)  # خالی = مقدار قبلی بماند
    else:
        out.append(line)
out += [f"{key}={value}" for key, value in updates.items() if value]
pathlib.Path(target).write_text("\n".join(out) + "\n")
PY

echo "تنظیمات در $TARGET ذخیره شد."

if [ "$TARGET" = "/etc/university-scheduler.env" ]; then
  systemctl restart university-scheduler
  sleep 4
  echo "وضعیت سرویس:"
  curl -s http://172.18.0.1:8021/api/teachers/golestan/status
  echo
fi