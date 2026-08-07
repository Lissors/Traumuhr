#!/bin/sh
# Soft-reboot vermeiden (systemd Stop-Timeouts ~90s).
# ESP.restart-Analog: sync + sofortiger Kernel-Reboot.
set -eu
/bin/sync
# SysRq: b = immediate reboot
if [ -w /proc/sys/kernel/sysrq ]; then
  echo 1 > /proc/sys/kernel/sysrq
fi
if [ -w /proc/sysrq-trigger ]; then
  echo b > /proc/sysrq-trigger
fi
# Fallback falls SysRq gesperrt
exec /usr/sbin/reboot -ff
