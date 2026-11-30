#!/usr/bin/env python3
"""Check the generated DBC files against frames packed the way the firmware packs them.

Needs cantools:  pip install cantools
Run:             python3 tests/test_dbc.py
"""

import struct
import sys
from pathlib import Path

import cantools

DBC_DIR = Path(__file__).resolve().parent.parent / "dbc"

# Frames packed like comm_can_send_status1..6() in comm/comm_can.c (big-endian).
FRAMES = {
    9: (struct.pack(">ihh", 12345, int(-23.4 * 10), int(0.456 * 1000)),
        {"ERPM": 12345, "Current_Motor": -23.4, "Duty_Cycle": 45.6}),
    14: (struct.pack(">ii", int(1.2345 * 1e4), int(0.5 * 1e4)),
         {"Amp_Hours": 1.2345, "Amp_Hours_Charged": 0.5}),
    15: (struct.pack(">ii", int(56.78 * 1e4), int(3.21 * 1e4)),
         {"Watt_Hours": 56.78, "Watt_Hours_Charged": 3.21}),
    16: (struct.pack(">hhhh", int(45.6 * 10), int(-5.2 * 10), int(-12.3 * 10), int(123.44 * 50)),
         {"Temp_Mosfet": 45.6, "Temp_Motor": -5.2, "Current_In": -12.3, "PID_Pos": 123.44}),
    27: (struct.pack(">ihh", -98765, int(48.3 * 10), 0),
         {"Tachometer": -98765, "Voltage_In": 48.3, "Reserved": 0}),
    58: (struct.pack(">hhhh", 1234, 3300, 0, -500),
         {"ADC1": 1.234, "ADC2": 3.3, "ADC3": 0.0, "PPM": -0.5}),
}


def check(db, vesc_id, prefix):
    for packet, (data, expected) in FRAMES.items():
        frame_id = (packet << 8) | vesc_id
        msg = db.get_message_by_frame_id(frame_id)
        assert msg.is_extended_frame, f"{msg.name} is not extended"
        decoded = msg.decode(data)
        for name, value in expected.items():
            key = f"VESC{vesc_id}_{name}" if prefix else name
            assert abs(decoded[key] - value) < 1e-6, f"{msg.name}.{key}: {decoded[key]} != {value}"


def main():
    singles = sorted(DBC_DIR.glob("vesc_id_[0-9][0-9][0-9].dbc"))
    assert singles, "no DBC files found, run tools/generate_dbc.py first"
    ids = []
    for path in singles:
        vesc_id = int(path.stem.split("_")[-1])
        db = cantools.database.load_file(path)
        assert len(db.messages) == 6, f"{path.name}: {len(db.messages)} messages"
        check(db, vesc_id, prefix=False)
        ids.append(vesc_id)

    combined = cantools.database.load_file(DBC_DIR / "vesc_id_all.dbc")
    assert len(combined.messages) == 6 * len(ids), "combined file has the wrong message count"
    for vesc_id in ids:
        check(combined, vesc_id, prefix=True)

    print(f"OK: {len(singles)} single-ID files and vesc_id_all.dbc decode correctly (IDs {ids[0]} to {ids[-1]})")


if __name__ == "__main__":
    sys.exit(main())
