# VESC CAN DBC files

DBC files for the CAN status messages of VESC motor controllers (firmware 7.00). Load one into your CAN logger or analysis tool to get speed, currents, temperatures, voltage and energy counters in physical units.

## Which file do I need?

| You have | Download |
|---|---|
| One VESC | `dbc/vesc_id_NNN.dbc`, where NNN is the VESC ID padded to three digits, e.g. [vesc_id_100.dbc](dbc/vesc_id_100.dbc) or [vesc_id_007.dbc](dbc/vesc_id_007.dbc) |
| Several VESCs on one bus | [vesc_id_all.dbc](dbc/vesc_id_all.dbc), IDs 0 to 127, with the ID in every message and signal name |

On GitHub, open the file and click **Download raw file**. The VESC ID is shown in VESC Tool under **App Settings > General > VESC ID**.

Files exist for IDs 0 to 127. A VESC with no ID set picks one in that range from its chip serial number. For an ID above 127, generate the file yourself (see below).

## What is in the files

| Message | Packet ID | Signals |
|---|---|---|
| Status 1 | 9 | ERPM, Current_Motor, Duty_Cycle |
| Status 2 | 14 | Amp_Hours, Amp_Hours_Charged |
| Status 3 | 15 | Watt_Hours, Watt_Hours_Charged |
| Status 4 | 16 | Temp_Mosfet, Temp_Motor, Current_In, PID_Pos |
| Status 5 | 27 | Tachometer, Voltage_In |
| Status 6 | 58 | ADC1, ADC2, ADC3, PPM |

Frame ID = (packet ID << 8) | VESC ID, 29-bit extended. Every signal has a comment saying what it is and how to use it. The VESC sends none of these until you switch them on in VESC Tool: see [docs/vesc_tool_setup.md](docs/vesc_tool_setup.md).

The files are encoded in Windows-1252, as most DBC tools expect.

## Generate and test

The files in `dbc/` are generated. Change [tools/generate_dbc.py](tools/generate_dbc.py), not the DBC files.

```bash
python3 tools/generate_dbc.py
```

```bash
python3 tools/generate_dbc.py --first 0 --last 253
```

The test packs frames the way the firmware does (`comm_can_send_status1..6()` in `comm/comm_can.c`) and decodes them with every file. It needs `pip install cantools`.

```bash
python3 tests/test_dbc.py
```
