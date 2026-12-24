#!/bin/sh
# The password and the address of the test phones come from .env, never from the image.
set -eu
umask 077
[ "${#PHONE_TEST_PASSWORD}" -ge 12 ] || { echo "PHONE_TEST_PASSWORD: 12 characters or more" >&2; exit 1; }
conf="${ASTERISK_CONF_DIR:-/etc/asterisk}"
: > "$conf/pjsip-accounts.conf"
for name in prova operatore; do
  printf '[%s]\ntype=auth\nauth_type=digest\nusername=%s\npassword=%s\n' \
    "$name" "$name" "$PHONE_TEST_PASSWORD" >> "$conf/pjsip-accounts.conf"
done
# Where the phones find us: inside Docker our own address is of no use to them.
printf 'external_signaling_address=%s\nexternal_media_address=%s\n' \
  "$PHONE_TEST_ADDRESS" "$PHONE_TEST_ADDRESS" > "$conf/pjsip-address.conf"
exec asterisk -f
