#!/usr/bin/env bash
set -euo pipefail

unit="${1:?usage: $0 <systemd-unit>}"
[[ "${unit}" =~ ^mis-vln-[A-Za-z0-9._-]+[.]service$ ]]
sender="1365895688@qq.com"
credential="/home/xky/.config/mis-vln/qq-smtp-auth"

while [[ "$(systemctl --user show "${unit}" --property=SubState --value)" =~ ^(start|running)$ ]]; do
  sleep 30
done
status="$(systemctl --user show "${unit}" --property=ExecMainStatus --value)"
[[ "${status}" =~ ^[0-9]+$ ]]
if [[ "${status}" == "0" ]]; then
  event="complete"
else
  event="failed"
fi

auth="$(<"${credential}")"
[[ "${auth}" =~ ^[A-Za-z0-9]+$ ]]
temporary="$(mktemp -d)"
cleanup() {
  find "${temporary}" -type f -delete
  rmdir "${temporary}"
}
trap cleanup EXIT

printf 'From: Mis-VLN <%s>\r\nTo: %s\r\nSubject: [Mis-VLN] %s: %s\r\nContent-Type: text/plain; charset=UTF-8\r\n\r\nHost: %s\r\nUnit: %s\r\nStatus: %s\r\nExit code: %s\r\nTime: %s\r\n' \
  "${sender}" "${sender}" "${event}" "${unit}" "$(hostname)" "${unit}" \
  "${event}" "${status}" "$(date --iso-8601=seconds)" >"${temporary}/message"
printf 'url = "smtps://smtp.qq.com:465"\nssl-reqd\nconnect-timeout = 15\nmax-time = 30\nlogin-options = "AUTH=LOGIN"\nuser = "%s:%s"\nmail-from = "%s"\nmail-rcpt = "%s"\nupload-file = "%s"\nsilent\nshow-error\n' \
  "${sender}" "${auth}" "${sender}" "${sender}" "${temporary}/message" >"${temporary}/curl.conf"
chmod 600 "${temporary}/curl.conf" "${temporary}/message"
curl --config "${temporary}/curl.conf"
