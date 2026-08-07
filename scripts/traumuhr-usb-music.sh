#!/bin/bash
# USB-Musikkarte → /mnt/traumuhr-usb + Symlink für MPD
set -u
MOUNT=/mnt/traumuhr-usb
LINK=/home/li/Traumuhr_Raspberry/assets/music/USB
LOG=/tmp/traum-usb-music.log
USER_NAME=li
UID_NUM=1000
GID_NUM=1000

log() { echo "$(date -Is) $*" >>"$LOG"; }

do_link() {
  mkdir -p "$(dirname "$LINK")"
  ln -sfn "$MOUNT" "$LINK"
  chown -h "$USER_NAME:$USER_NAME" "$LINK" 2>/dev/null || true
}

mpc_update() {
  export XDG_RUNTIME_DIR=/run/user/"$UID_NUM"
  export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/"$UID_NUM"/bus
  sudo -u "$USER_NAME" env XDG_RUNTIME_DIR="$XDG_RUNTIME_DIR" \
    DBUS_SESSION_BUS_ADDRESS="$DBUS_SESSION_BUS_ADDRESS" \
    mpc --quiet update 2>/dev/null || true
}

mount_dev() {
  local dev="$1"
  [ -b "$dev" ] || return 1
  mkdir -p "$MOUNT"
  if mountpoint -q "$MOUNT"; then
    log "already mounted $MOUNT"
    do_link
    return 0
  fi
  # exfat/vfat: Dateien als li lesbar
  local fstype
  fstype=$(blkid -o value -s TYPE "$dev" 2>/dev/null || echo "")
  case "$fstype" in
    exfat|vfat)
      mount -t "$fstype" -o "uid=${UID_NUM},gid=${GID_NUM},umask=022,noatime" "$dev" "$MOUNT"
      ;;
    ntfs|ntfs3)
      mount -t ntfs3 -o "uid=${UID_NUM},gid=${GID_NUM},umask=022,noatime" "$dev" "$MOUNT" \
        || mount -t ntfs-3g -o "uid=${UID_NUM},gid=${GID_NUM},umask=022,noatime" "$dev" "$MOUNT"
      ;;
    ext4|ext3|ext2)
      mount -o noatime "$dev" "$MOUNT"
      ;;
    *)
      mount -o "uid=${UID_NUM},gid=${GID_NUM},umask=022,noatime" "$dev" "$MOUNT" || mount "$dev" "$MOUNT"
      ;;
  esac
  log "mounted $dev ($fstype) -> $MOUNT"
  do_link
  mpc_update
}

unmount_all() {
  if mountpoint -q "$MOUNT"; then
    umount "$MOUNT" 2>/dev/null || umount -l "$MOUNT" 2>/dev/null || true
    log "unmounted $MOUNT"
  fi
  mpc_update
}

# Beim Boot / manuell: erste USB-Partition mit Dateisystem finden
auto_find() {
  local p
  for p in /dev/sd[a-z][0-9]* /dev/sd[a-z]; do
    [ -b "$p" ] || continue
    # TRAN oft nur am Disk-Device (sda), nicht an sda1
    local tran base
    tran=$(lsblk -no TRAN "$p" 2>/dev/null | head -1 | tr -d '[:space:]')
    if [ -z "$tran" ]; then
      base=$(lsblk -no PKNAME "$p" 2>/dev/null | head -1 | tr -d '[:space:]')
      [ -n "$base" ] && tran=$(lsblk -no TRAN "/dev/$base" 2>/dev/null | head -1 | tr -d '[:space:]')
    fi
    if [ "$tran" != "usb" ]; then
      if readlink -f "/sys/class/block/$(basename "$p")" 2>/dev/null | grep -q /usb; then
        tran=usb
      else
        continue
      fi
    fi
    local ft
    ft=$(blkid -o value -s TYPE "$p" 2>/dev/null || true)
    [ -n "$ft" ] || continue
    log "try $p tran=$tran ft=$ft"
    mount_dev "$p" && return 0
  done
  return 1
}

cmd="${1:-auto}"
case "$cmd" in
  add)
    # %k = sda1 → /dev/sda1
    dev="/dev/${2:-}"
    sleep 0.8
    mount_dev "$dev"
    ;;
  remove)
    unmount_all
    ;;
  auto|*)
    auto_find || log "no usb music partition found"
    ;;
esac
