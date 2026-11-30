#!/usr/bin/env python3
"""Generate DBC files for the VESC CAN status messages.

Writes one DBC per VESC ID (dbc/vesc_id_NNN.dbc) and one combined DBC
with every ID in the range (dbc/vesc_id_all.dbc).

Frame layout follows comm_can_send_status1..6() in comm/comm_can.c of the
VESC firmware (https://github.com/vedderb/bldc), firmware 7.00.

Usage:
    python3 tools/generate_dbc.py              # IDs 0 to 127
    python3 tools/generate_dbc.py --first 0 --last 253
"""

import argparse
from pathlib import Path

EXTENDED_FLAG = 0x80000000  # DBC marks 29-bit IDs by setting bit 31

# Signal: (name, start_bit, length, factor, min, max, unit, comment)
# All signals are big-endian (Motorola, @0) and signed (-).
MESSAGES = [
    (9, "Status_1",
     "CAN_PACKET_STATUS (packet 9). Speed, motor current and duty cycle. "
     "Usually the fastest message, e.g. 50 Hz.",
     [
         ("ERPM", 7, 32, 1, -2147483648, 2147483647, "ERPM",
          "Electrical RPM (mc_interface_get_rpm). Mechanical RPM = ERPM / motor pole pairs. "
          "Negative when the motor turns backwards."),
         ("Current_Motor", 39, 16, 0.1, -3276.8, 3276.7, "A",
          "Filtered motor current (mc_interface_get_tot_current_filtered). "
          "Positive when driving, negative when braking."),
         ("Duty_Cycle", 55, 16, 0.1, -100, 100, "%",
          "Modulation duty cycle in percent. The firmware sends duty x 1000, so the resolution is 0.1 %. "
          "Negative when the motor turns backwards. Near 95 % the controller is close to its voltage limit."),
     ]),
    (14, "Status_2",
     "CAN_PACKET_STATUS_2 (packet 14). Charge counters. They count from power-up "
     "and are not reset by sending this message.",
     [
         ("Amp_Hours", 7, 32, 0.0001, -214748.3648, 214748.3647, "Ah",
          "Charge taken from the input supply since power-up (mc_interface_get_amp_hours). "
          "Sent as Ah x 10000."),
         ("Amp_Hours_Charged", 39, 32, 0.0001, -214748.3648, 214748.3647, "Ah",
          "Charge fed back into the input supply by regenerative braking since power-up. "
          "Sent as Ah x 10000."),
     ]),
    (15, "Status_3",
     "CAN_PACKET_STATUS_3 (packet 15). Energy counters. They count from power-up "
     "and are not reset by sending this message.",
     [
         ("Watt_Hours", 7, 32, 0.0001, -214748.3648, 214748.3647, "Wh",
          "Energy taken from the input supply since power-up (mc_interface_get_watt_hours). "
          "Sent as Wh x 10000, so the counter wraps after about 214748 Wh."),
         ("Watt_Hours_Charged", 39, 32, 0.0001, -214748.3648, 214748.3647, "Wh",
          "Energy fed back into the input supply by regenerative braking since power-up. "
          "Sent as Wh x 10000."),
     ]),
    (16, "Status_4",
     "CAN_PACKET_STATUS_4 (packet 16). Temperatures, input current and position-controller angle.",
     [
         ("Temp_Mosfet", 7, 16, 0.1, -3276.8, 3276.7, "°C",
          "Filtered power stage (MOSFET) temperature. Current derating starts at the "
          "MOSFET temperature limits set in Motor Settings."),
         ("Temp_Motor", 23, 16, 0.1, -3276.8, 3276.7, "°C",
          "Filtered motor temperature. Only valid when a motor temperature sensor is fitted "
          "and selected in Motor Settings; otherwise the value is meaningless."),
         ("Current_In", 39, 16, 0.1, -3276.8, 3276.7, "A",
          "Filtered input (battery) current. Positive when drawing from the battery, "
          "negative when charging it through regenerative braking."),
         ("PID_Pos", 55, 16, 0.02, -655.36, 655.34, "deg",
          "Angle used by the position controller, in degrees (mc_interface_get_pid_pos_now). "
          "Sent as degrees x 50, so the resolution is 0.02 deg. "
          "Only useful with an encoder or in position control mode."),
     ]),
    (27, "Status_5",
     "CAN_PACKET_STATUS_5 (packet 27). Tachometer and input voltage.",
     [
         ("Tachometer", 7, 32, 1, -2147483648, 2147483647, "steps",
          "Signed motor step counter since power-up, 6 steps per electrical revolution. "
          "Mechanical revolutions = Tachometer / (6 x pole pairs). Counts down when the motor "
          "turns backwards. Distance = revolutions x wheel circumference / gear ratio."),
         ("Voltage_In", 39, 16, 0.1, -3276.8, 3276.7, "V",
          "Filtered input (battery) voltage at the controller."),
         ("Reserved", 55, 16, 1, -32768, 32767, "",
          "Always 0 in the current firmware."),
     ]),
    (58, "Status_6",
     "CAN_PACKET_STATUS_6 (packet 58). Raw ADC pin voltages and decoded PPM input.",
     [
         ("ADC1", 7, 16, 0.001, -32.768, 32.767, "V",
          "Voltage at the ADC1 input pin, after the board input divider if there is one."),
         ("ADC2", 23, 16, 0.001, -32.768, 32.767, "V", "Voltage at the ADC2 input pin."),
         ("ADC3", 39, 16, 0.001, -32.768, 32.767, "V", "Voltage at the ADC3 input pin."),
         ("PPM", 55, 16, 0.001, -32.768, 32.767, "",
          "Decoded PPM/servo input, -1 to 1 (servodec_get_servo). Holds the last value; "
          "0 if no PPM signal has been seen."),
     ]),
]

HEADER = """VERSION "{version}"


NS_ :
\tNS_DESC_
\tCM_
\tBA_DEF_
\tBA_
\tVAL_
\tCAT_DEF_
\tCAT_
\tFILTER
\tBA_DEF_DEF_
\tEV_DATA_
\tENVVAR_DATA_
\tSGTYPE_
\tSGTYPE_VAL_
\tBA_DEF_SGTYPE_
\tBA_SGTYPE_
\tSIG_TYPE_REF_
\tVAL_TABLE_
\tSIG_GROUP_
\tSIG_VALTYPE_
\tSIGTYPE_VALTYPE_
\tBO_TX_BU_
\tBA_DEF_REL_
\tBA_REL_
\tBA_DEF_DEF_REL_
\tBU_SG_REL_
\tBU_EV_REL_
\tBU_BO_REL_
\tSG_MUL_VAL_

BS_:

BU_: {nodes}

"""

DB_COMMENT = (
    "VESC CAN status messages, {what}. "
    "Frame ID = (packet ID << 8) | VESC ID, 29-bit extended frame. "
    "Every field is a big-endian (Motorola) signed integer; the factor in each signal "
    "undoes the scaling the firmware applies before sending. "
    "Nothing is sent until the messages are ticked under Can Messages Rate 1 or 2 "
    "(VESC Tool: App Settings > General), and only while CAN Mode is VESC (not UAVCAN and VESC). "
    "Source: comm_can_send_status1..6() in comm/comm_can.c, VESC firmware 7.00. "
    "Generated by tools/generate_dbc.py, {repo}."
)

REPO_URL = "https://github.com/DQ-Drives/vesc-dbc"
VERSION = "1.0.0"


def fmt(x):
    """Number formatting without trailing zeros or exponent notation."""
    if isinstance(x, int) or float(x).is_integer():
        return str(int(x))
    return f"{x:.6f}".rstrip("0").rstrip(".")


def dbc_id(packet, vesc_id):
    return EXTENDED_FLAG | (packet << 8) | vesc_id


def build(ids, prefix_signals):
    nodes = " ".join(f"VESC{i}" for i in ids)
    if len(ids) == 1:
        what = f"VESC ID {ids[0]} (VESC Tool: App Settings > General > VESC ID)"
    else:
        what = f"VESC IDs {ids[0]} to {ids[-1]}"
    out = [HEADER.format(version=VERSION, nodes=nodes)]
    comments = [f'CM_ "{DB_COMMENT.format(what=what, repo=REPO_URL)}";']
    attrs = []

    for vid in ids:
        for packet, mname, mcomment, signals in MESSAGES:
            fid = dbc_id(packet, vid)
            out.append(f"BO_ {fid} VESC{vid}_{mname}: 8 VESC{vid}")
            comments.append(f'CM_ BO_ {fid} "VESC ID {vid}, {mcomment}";')
            attrs.append(f'BA_ "VFrameFormat" BO_ {fid} 1;')
            for name, start, length, factor, lo, hi, unit, scomment in signals:
                sname = f"VESC{vid}_{name}" if prefix_signals else name
                out.append(
                    f" SG_ {sname} : {start}|{length}@0- ({fmt(factor)},0) "
                    f'[{fmt(lo)}|{fmt(hi)}] "{unit}" Vector__XXX'
                )
                comments.append(f'CM_ SG_ {fid} {sname} "{scomment}";')
            out.append("")

    out.append("")
    out.extend(comments)
    out.extend([
        'BA_DEF_ BO_ "VFrameFormat" ENUM "StandardCAN","ExtendedCAN","reserved","J1939PG";',
        'BA_DEF_ "BusType" STRING ;',
        'BA_DEF_ "DatabaseVersion" STRING ;',
        'BA_DEF_DEF_ "VFrameFormat" "ExtendedCAN";',
        'BA_DEF_DEF_ "BusType" "CAN";',
        'BA_DEF_DEF_ "DatabaseVersion" "";',
        'BA_ "BusType" "CAN";',
        f'BA_ "DatabaseVersion" "{VERSION}";',
    ])
    out.extend(attrs)
    text = "\n".join(out) + "\n"
    assert all(c.count('"') == 2 for c in comments), "comment text must not contain quotes"
    return text


def write(path, text):
    # DBC tools read Windows-1252; keep the file in that encoding.
    path.write_bytes(text.encode("cp1252"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--first", type=int, default=0, help="first VESC ID (default 0)")
    ap.add_argument("--last", type=int, default=127, help="last VESC ID (default 127)")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent / "dbc")
    args = ap.parse_args()
    if not 0 <= args.first <= args.last <= 254:
        ap.error("IDs must satisfy 0 <= first <= last <= 254 (255 is broadcast)")

    args.out.mkdir(parents=True, exist_ok=True)
    ids = list(range(args.first, args.last + 1))
    for vid in ids:
        write(args.out / f"vesc_id_{vid:03d}.dbc", build([vid], prefix_signals=False))
    write(args.out / "vesc_id_all.dbc", build(ids, prefix_signals=True))
    print(f"Wrote {len(ids)} single-ID files and vesc_id_all.dbc to {args.out}")


if __name__ == "__main__":
    main()
