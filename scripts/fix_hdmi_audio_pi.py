"""Install 1024x600+audio EDID so iPistBit onboard speakers get HDMI audio on Pi 5."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = (os.environ.get("TRAUMUHR_PI_HOST") or os.environ.get("TRAUMUHR_PI_HOSTNAME") or "Traumuhr.local").strip()
USER = os.environ.get("TRAUMUHR_PI_USER", "li")
PASS = os.environ.get("TRAUMUHR_PI_PASS", "piin")

sys.path.insert(0, str(ROOT / "scripts"))
from make_edid_1024x600_audio import build_edid  # noqa: E402


def run(c: paramiko.SSHClient, cmd: str, timeout: int = 60) -> str:
    print(">>>", cmd[:120])
    _i, o, e = c.exec_command(cmd, timeout=timeout)
    out = o.read().decode("utf-8", "replace")
    err = e.read().decode("utf-8", "replace")
    sys.stdout.write(out)
    if err.strip():
        sys.stdout.write(err)
    return out + err


def main() -> int:
    edid = build_edid()
    local = ROOT / "assets" / "edid" / "1024x600_audio.bin"
    local.parent.mkdir(parents=True, exist_ok=True)
    local.write_bytes(edid)
    print("local", local, len(edid))

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(
        HOST,
        username=USER,
        password=PASS,
        timeout=15,
        allow_agent=False,
        look_for_keys=False,
    )

    run(c, f"echo {PASS} | sudo -S mkdir -p /lib/firmware/edid")
    sftp = c.open_sftp()
    sftp.put(str(local), "/tmp/1024x600_audio.bin")
    sftp.close()
    run(
        c,
        f"echo {PASS} | sudo -S install -m 644 /tmp/1024x600_audio.bin "
        "/lib/firmware/edid/1024x600_audio.bin && ls -l /lib/firmware/edid/",
    )

    run(
        c,
        f"echo {PASS} | sudo -S python3 - <<'PY'\n"
        "from pathlib import Path\n"
        "p = Path('/boot/firmware/cmdline.txt')\n"
        "parts = p.read_text().strip().split()\n"
        "keep = [x for x in parts if not x.startswith('drm.edid_firmware=') "
        "and not x.startswith('video=HDMI-A-1:')]\n"
        "keep.append('drm.edid_firmware=HDMI-A-1:edid/1024x600_audio.bin')\n"
        "new = ' '.join(keep) + '\\n'\n"
        "p.write_text(new)\n"
        "print(new)\n"
        "PY",
        timeout=30,
    )

    run(
        c,
        f"echo {PASS} | sudo -S bash -c '"
        "mkdir -p /etc/initramfs-tools/hooks; "
        "cat > /etc/initramfs-tools/hooks/traum_edid <<\"EOF\"\n"
        "#!/bin/sh\n"
        "PREREQ=\"\"\n"
        "prereqs() { echo \"$PREREQ\"; }\n"
        "case $1 in prereqs) prereqs; exit 0;; esac\n"
        ". /usr/share/initramfs-tools/hook-functions\n"
        "mkdir -p \"${DESTDIR}/lib/firmware/edid\"\n"
        "cp -a /lib/firmware/edid/1024x600_audio.bin \"${DESTDIR}/lib/firmware/edid/\" || true\n"
        "EOF\n"
        "chmod +x /etc/initramfs-tools/hooks/traum_edid; "
        "update-initramfs -u"
        "'",
        timeout=120,
    )

    run(
        c,
        f"echo {PASS} | sudo -S python3 - <<'PY'\n"
        "from pathlib import Path\n"
        "p = Path('/boot/firmware/config.txt')\n"
        "t = p.read_text()\n"
        "block = '''\\n"
        "# Traumuhr: force HDMI audio for iPistBit 7in panel speakers\\n"
        "hdmi_force_hotplug=1\\n"
        "hdmi_drive=2\\n"
        "'''\\n"
        "if 'Traumuhr: force HDMI audio' not in t:\n"
        "    p.write_text(t.rstrip() + block)\n"
        "    print('config.txt patched')\n"
        "else:\n"
        "    print('config.txt already patched')\n"
        "PY",
        timeout=30,
    )

    print("Reboot for EDID…")
    run(c, f"echo {PASS} | sudo -S reboot", timeout=10)
    c.close()

    print("Waiting for Pi…")
    for i in range(36):
        time.sleep(5)
        try:
            c2 = paramiko.SSHClient()
            c2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            c2.connect(
                HOST,
                username=USER,
                password=PASS,
                timeout=8,
                allow_agent=False,
                look_for_keys=False,
            )
            out = run(
                c2,
                "export XDG_RUNTIME_DIR=/run/user/1000; "
                "echo -n edid_bytes=; wc -c < /sys/class/drm/card1-HDMI-A-1/edid; echo; "
                "od -An -tx1 /sys/class/drm/card1-HDMI-A-1/edid | sed -n '9,12p'; "
                "grep -E 'sad_count|monitor_name' /proc/asound/card0/eld* 2>/dev/null; "
                "wpctl status 2>/dev/null | sed -n '/Audio/,/Video/p'; "
                "systemctl --user is-active traumuhr.service || true",
                timeout=25,
            )
            c2.close()
            if "Dummy Output" not in out and "HDMI" in out:
                print("HDMI audio sink looks good")
            else:
                print("EDID present — check sink/speakers")
            print("DONE")
            return 0
        except Exception as e:
            print(f"… wait {i*5}s ({e.__class__.__name__})")
    print("Pi did not come back in time")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
