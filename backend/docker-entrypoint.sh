#!/bin/sh
set -eu

media_root="${DWP_PRIVATE_MEDIA_ROOT:-/app/private_media}"
mkdir -p "$media_root"
chown dwp:dwp "$media_root"
exec gosu dwp "$@"
