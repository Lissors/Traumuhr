"""Build a minimal EDID 1.3 + CEA-861 block: 1024x600@60 + LPCM stereo audio.

Used to force HDMI audio on the Traumuhr panel (iPistBit 7" 1024x600) that omits ELD/SAD.
"""
from __future__ import annotations


def _checksum(block: bytearray) -> int:
    return (256 - (sum(block[:127]) % 256)) % 256


def _dtd_1024x600() -> bytes:
    """Detailed Timing Descriptor from modeline:
    48.96 1024 1064 1168 1312 600 601 604 622 -HSync -VSync
    """
    clock = 4896  # 10 kHz units
    h_active, h_blank = 1024, 288  # 1312-1024
    v_active, v_blank = 600, 22  # 622-600
    h_sync_off, h_sync_width = 40, 104  # 1064-1024, 1168-1064
    v_sync_off, v_sync_width = 1, 3
    d = bytearray(18)
    d[0] = clock & 0xFF
    d[1] = (clock >> 8) & 0xFF
    d[2] = h_active & 0xFF
    d[3] = h_blank & 0xFF
    d[4] = ((h_active >> 8) & 0xF) << 4 | ((h_blank >> 8) & 0xF)
    d[5] = v_active & 0xFF
    d[6] = v_blank & 0xFF
    d[7] = ((v_active >> 8) & 0xF) << 4 | ((v_blank >> 8) & 0xF)
    d[8] = h_sync_off & 0xFF
    d[9] = h_sync_width & 0xFF
    d[10] = ((v_sync_off & 0xF) << 4) | (v_sync_width & 0xF)
    d[11] = (
        ((h_sync_off >> 8) & 0x3) << 6
        | ((h_sync_width >> 8) & 0x3) << 4
        | ((v_sync_off >> 4) & 0x3) << 2
        | ((v_sync_width >> 4) & 0x3)
    )
    # digital separate sync; non-interlaced (typical iPistBit 7")
    d[17] = 0x18
    return bytes(d)


def build_edid() -> bytes:
    b = bytearray(128)
    # Header
    b[0:8] = bytes([0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00])
    # Manufacturer "IPB" (iPistBit): compressed ASCII
    # I=9, P=16, B=2 → ((9&0x1f)<<10)|((16&0x1f)<<5)|(2&0x1f) = 0x2A02
    b[8] = 0x2A
    b[9] = 0x02
    b[10] = 0x01  # product code lo
    b[11] = 0x00
    b[12:16] = b"\x01\x00\x00\x00"  # serial
    b[16] = 0xFF  # week
    b[17] = 0x22  # year 2024 → 2024-1990=34=0x22
    b[18] = 0x01  # EDID version
    b[19] = 0x03  # revision
    # Basic display params: digital input
    b[20] = 0x80
    b[21] = 15  # h size cm approx
    b[22] = 9  # v size cm approx
    b[23] = 0x78  # gamma 2.2
    b[24] = 0x0A  # features: preferred timing in DTD0, standard sRGB-ish
    # Chromaticity (dummy but non-zero-ish)
    b[25:35] = bytes(
        [0xEE, 0x91, 0xA3, 0x54, 0x4C, 0x99, 0x26, 0x0F, 0x50, 0x54]
    )
    # Established timings none
    b[35:38] = bytes(3)
    # Standard timings: 8 unused (0x01 0x01 ...)
    for i in range(8):
        b[38 + i * 2] = 0x01
        b[39 + i * 2] = 0x01
    # Descriptor 0: preferred detailed timing 1024x600
    b[54:72] = _dtd_1024x600()
    # Descriptor 1: monitor name
    name = bytearray(18)
    name[0:3] = bytes([0x00, 0x00, 0x00])
    name[3] = 0xFC  # monitor name tag
    name[4] = 0x00
    label = b"Traumuhr 7in"
    name[5 : 5 + len(label)] = label
    for i in range(5 + len(label), 18):
        name[i] = 0x0A if i == 5 + len(label) else 0x20
    b[72:90] = name
    # Descriptor 2: unused/dummy range limits-ish → empty (0x00 0x00 0x00 0x10)
    rng = bytearray(18)
    rng[3] = 0x10
    b[90:108] = rng
    # Descriptor 3: unused
    unused = bytearray(18)
    unused[3] = 0x10
    b[108:126] = unused
    # Extension count: 1 CEA block
    b[126] = 0x01
    b[127] = _checksum(b)

    # CEA-861 extension: Audio DB + Speaker Allocation + HDMI VSDB.
    # HDMI VSDB (OUI 00-0C-03) is required so drm sets display_info.is_hdmi —
    # without it vc4 treats the link as DVI and audio open returns ENOTSUPP.
    c = bytearray(128)
    c[0] = 0x02  # CEA
    c[1] = 0x03  # version
    c[3] = 0x40  # basic audio supported
    off = 4
    # Audio Data Block: tag=1, length=3 → 0x23; LPCM 2ch 32/44.1/48, 16/20/24-bit
    c[off : off + 4] = bytes([0x23, 0x09, 0x07, 0x07])
    off += 4
    # Speaker Allocation Data Block: tag=4, length=3 → 0x83; FL/FR
    c[off : off + 4] = bytes([0x83, 0x01, 0x00, 0x00])
    off += 4
    # HDMI Vendor-Specific Data Block: tag=3, length=5 → 0x65
    # OUI little-endian 03 0C 00, physical address 1.0.0.0
    c[off : off + 6] = bytes([0x65, 0x03, 0x0C, 0x00, 0x10, 0x00])
    off += 6
    c[2] = off  # DTD start (none required)
    c[127] = _checksum(c)
    return bytes(b) + bytes(c)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    out = Path(sys.argv[1] if len(sys.argv) > 1 else "1024x600_audio.bin")
    data = build_edid()
    out.write_bytes(data)
    print(f"wrote {out} ({len(data)} bytes) checksums ok")
