# VESC CAN telemetry: setup guide

How to make one VESC send live data on the CAN bus and decode it with a DBC file from this repository. The examples use VESC ID 100 and [vesc_id_100.dbc](../dbc/vesc_id_100.dbc). For another ID, use the matching file from [dbc/](../dbc/).

- Firmware: VESC firmware 7.00 ([vedderb/bldc](https://github.com/vedderb/bldc))
- VESC Tool: setting names taken from the VESC Tool 7.00 parameter file (`res/config/7.00/parameters_appconf.xml` in the [vesc_tool](https://github.com/vedderb/vesc_tool) repository)
- Protocol reference: [documentation/comm_can.md](https://github.com/vedderb/bldc/blob/master/documentation/comm_can.md) in the firmware repository, source in `comm/comm_can.c`

## What the VESC sends

The VESC can send six status messages. All of them are 8-byte frames with 29-bit extended IDs: frame ID = (packet ID << 8) | VESC ID. Every value is a big-endian signed integer. The DBC holds the scale factors.

| Message | Packet ID | Frame ID for VESC ID 100 | Content |
|---|---|---|---|
| Status 1 | 9 | 0x00000964 | ERPM, motor current, duty cycle |
| Status 2 | 14 | 0x00000E64 | Ah drawn, Ah regenerated |
| Status 3 | 15 | 0x00000F64 | Wh drawn, Wh regenerated |
| Status 4 | 16 | 0x00001064 | MOSFET temperature, motor temperature, input current, PID position |
| Status 5 | 27 | 0x00001B64 | Tachometer, input voltage |
| Status 6 | 58 | 0x00003A64 | ADC1, ADC2, ADC3, PPM input |

None of them is sent by default. You choose which ones are sent, and how often, in VESC Tool.

## Set up the VESC in VESC Tool

1. Connect to the VESC directly over USB. If you change the VESC ID while you are connected through CAN forwarding, VESC Tool loses the connection.
2. Open **App Settings > General**, tab **General**.
3. Set these fields:

   | Field | Value | Notes |
   |---|---|---|
   | VESC ID | 100 | Must match the DBC file you use. The firmware default is -1, which means the ID is derived from the chip serial number and differs from board to board. |
   | CAN Baud Rate | CAN_BAUD_500K | Default. Every device on the bus, including the logger, must use the same rate. |
   | CAN Mode | VESC | Status messages are only sent in mode VESC. In UAVCAN and VESC they are not sent. |
   | Can Status Rate 1 | 50 Hz | Rate for the fast group. |
   | Can Messages Rate 1 | Status 1, Status 4, Status 5 | Speed, currents, temperatures, voltage. |
   | Can Status Rate 2 | 5 Hz | Rate for the slow group. |
   | Can Messages Rate 2 | Status 2, Status 3 | Ah and Wh counters change slowly. |

4. Click **Write App Configuration**. The settings are stored in flash and take effect at once, including a new baud rate. No reboot is needed.

The two groups are independent. A message ticked in both groups is sent at both rates. Set a rate to 0 to stop that group.

The FOC detection command (`COMM_DETECT_APPLY_ALL_FOC`) can ask the firmware to switch status messages on. The firmware then overwrites Can Messages Rate 1 with Status 1 to 4. Check these fields again after running the motor setup wizard.

## Wire the bus

- Connect CANH, CANL and GND between the VESC and the logger.
- Terminate the bus with 120 Ω at both ends, and only there. With one VESC and one logger that means one resistor at each device. Check whether the VESC or the logger already has a termination resistor fitted.
- At least one other node must acknowledge the frames. A logger in listen-only (silent) mode does not acknowledge. With no acknowledging node the VESC keeps retrying the first frame and the bus fills with error frames.

## Check that it works

With a SocketCAN interface on Linux:

```bash
sudo ip link set can0 up type can bitrate 500000
```

```bash
candump -t a can0
```

You should see frames with IDs `00000964`, `00001064`, `00001B64` about every 20 ms and `00000E64`, `00000F64` about every 200 ms.

To decode them with the DBC (needs `pip install cantools`):

```bash
candump can0 | python3 -m cantools decode dbc/vesc_id_100.dbc
```

Most other loggers and analysis tools (PCAN-View, CANalyzer, SavvyCAN, CANedge with asammdf) can load the DBC directly.

If nothing arrives, check in this order: CAN Mode is VESC, at least one message is ticked and its rate is not 0, the baud rates match, termination is fitted, and some node acknowledges.

## Reading the values

- **ERPM** is electrical RPM. Mechanical RPM = ERPM / pole pairs.
- **Duty_Cycle** is in percent. Values near 95 % mean the controller is close to its voltage limit.
- **Current_Motor** is motor current, **Current_In** is battery current. Both are negative while braking.
- **Tachometer** counts 6 steps per electrical revolution since power-up. Mechanical revolutions = Tachometer / (6 × pole pairs).
- **Amp_Hours**, **Watt_Hours** and their **_Charged** versions count from power-up.
- **Temp_Motor** is only valid when a motor temperature sensor is fitted and selected in Motor Settings.
- **PID_Pos** is only useful with an encoder or in position control.

## Bus load

An 8-byte extended frame is 128 bits plus up to about 29 stuff bits. The example setup sends 150 frames per second at 50 Hz and 10 frames per second at 5 Hz, about 25 kbit/s, which is around 5 % of a 500 kbit/s bus. Plenty of room is left for other devices.

The firmware waits 10000 / rate ticks of 0.1 ms between sends, so high rates are rounded: 300 Hz becomes about 303 Hz, and the time to send the frames adds a little on top.

## Using a different VESC ID

Download `dbc/vesc_id_NNN.dbc` with NNN = your VESC ID, padded to three digits (ID 7 is `vesc_id_007.dbc`). Files exist for IDs 0 to 127, which covers every ID the firmware picks on its own. For several VESCs on one bus, use `vesc_id_all.dbc`; its message and signal names start with the ID, for example `VESC100_Status_1` and `VESC100_ERPM`.

Each frame ID ends with the VESC ID in the low byte. For VESC ID 42 (0x2A), Status 1 becomes 0x0000092A, which is 2346, and 2346 + 2147483648 = 2147485994 in the DBC. The DBC stores extended IDs with bit 31 set, which is why the IDs in the file are 0x80000000 higher than the frame IDs.

## Open points for the full guide

- Dual-motor hardware: the second motor reports with VESC ID + 1.
- Several VESCs on one bus: ID planning and logging with `vesc_id_all.dbc`.
- Lisp scripts for custom telemetry frames beyond the six status messages.
- Logging hardware and software choices, timestamps, file formats.
- Screenshots of the VESC Tool pages (the field names above come from the parameter file and have not been checked against screenshots).
- Sending commands over CAN (current, duty, RPM) and the CAN timeout.
