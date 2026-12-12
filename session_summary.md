# Session summary: arm power fault and conveyor stepper test

Date: 2026-11-25. Branch: `laptop-camera-test`. Test sketches live in `C:\Users\user\arm_rig\`.

## Project

- Graduation project: an intelligent conveyor sorting line.
- Arm: 6-DOF arm with 6x MG996R servos, driven by an Arduino Uno and a PCA9685 at I2C address 0x40.
- Arm power: a 5 V switching supply trimmed to 5.5 V.
- Belt drive: NEMA 23 stepper (57HD6013, rated current unknown), TB6600 driver, 24 V 5 A 120 W switching supply.

## Findings

### Arm power fault
- The PCA9685 signal side is verified OK.
- Servos work on USB power.
- The fault is the 5.5 V supply: its voltage, its current capacity, or its wiring.
- Next action: measure it with a meter, check its label rating, or replace it.
- Replacement spec: 5-6 V (set 5.5 V, never above 6 V), at least 5 A, 10 A recommended.
- Add a 470-1000 uF capacitor across V+ and GND.

### Voltage converters
- Buck converters lower voltage. Examples: LM2596 3 A (too weak for 6 servos), XL4015 5 A, XL4016 8 A, 300 W 20 A modules.
- Boost converters raise voltage. Examples: XL6009, MT3608.
- Buck-boost converters do both.

### Belt supply
The 24 V 5 A 120 W supply is suitable for the TB6600 and the NEMA 23.

## Stepper test

### Files
- Sketch: `C:\Users\user\arm_rig\stepper_step_test\stepper_step_test.ino`. It compiles to 2470 bytes with no warnings.
- Wiring diagram: `C:\Users\user\arm_rig\stepper_wiring.html`. It shows the motor leads in their real colours and includes the connection tables, switch tables, order of steps, and warnings.

### Wiring
| From | To |
|---|---|
| Supply +V | TB6600 VCC (red wire) |
| Supply COM (same as V-) | TB6600 GND (black wire) |
| Arduino D3 | PUL+ |
| Arduino D4 | DIR+ |
| Arduino D5 | ENA+ |
| Arduino GND | PUL-, DIR-, ENA- |
| Motor black | A+ |
| Motor green | A- |
| Motor red | B+ |
| Motor blue | B- |

- Supply mains side: L (brown), N (blue), earth (green/yellow).
- Never connect earth to TB6600 GND.
- ENA+ LOW means the driver is enabled. HIGH means the motor is free.

### Motor lead check
- The colours assume the most common 4-wire code: black/green are coil A, red/blue are coil B.
- Confirm with a meter on ohms. Each pair should read 1-3 ohms. Black to red should read open.
- Check without a meter: twist two leads together. If the shaft gets harder to turn, the two leads are one coil.
- If the motor buzzes but does not turn, the pairs are mixed.
- If it turns the wrong way, swap black and green.

### TB6600 switches
- Microstep: S1 S2 S3 = ON ON OFF for full step (1.8 degrees per pulse, 200 pulses per turn). This matches the table on the case.
- Current: start at 0.5 A (S4 S5 S6 = ON ON ON). The motor's rated current is still unknown.
- Never set the current above the motor's label rating.

| Current | S4 S5 S6 |
|---|---|
| 0.5 A | ON ON ON |
| 1.0 A | ON OFF ON |
| 1.5 A | ON ON OFF |
| 2.0 A | ON OFF OFF |
| 2.5 A | OFF ON ON |
| 2.8 A | OFF OFF ON |
| 3.0 A | OFF ON OFF |
| 3.5 A | OFF OFF OFF |

If the table on the case differs from this one, follow the case.

### Sketch settings
- First version: one 1.8 degree step every 1.5 s, which takes 5 minutes per turn. It was slow by design.
- Current version: each move is a burst of pulses, then a pause.

```cpp
const int STEPS_PER_MOVE = 50;             // 50 x 1.8 = 90 degrees (200 = one full turn)
const unsigned long STEP_DELAY_MS = 1500;  // pause between moves, in ms
const unsigned long PULSE_GAP_MS = 5;      // time between pulses inside a move (below 3 may stall)
```

- Each move is 90 degrees (a quarter turn), followed by a 1.5 s pause.
- The Serial Monitor (115200 baud) prints `Move 1: 90.0 degrees`, `Move 2: ...`, and so on.

| STEPS_PER_MOVE | Move size |
|---|---|
| 5 | 9 degrees |
| 25 | 45 degrees |
| 50 | 90 degrees |
| 100 | half a turn |
| 200 | one full turn |

### Speed
- Stepper speed depends only on the pulse rate, not on the supply voltage.
- A 5 ms gap between pulses gives 1 turn per second at full step.
- If the motor stalls or buzzes during a move, raise `PULSE_GAP_MS` or raise the current. Never set the current above the motor's rating.

## Warnings
- Never unplug the motor wires while the driver is powered. This can destroy the TB6600.
- The supply's L, N and earth screws carry 220 V AC. Unplug the supply before touching them.
- Keep the 24 V supply away from the servos and the PCA9685.
- If the motor or the driver gets hot, the current setting is too high.

## Still open
- The motor's rated current: send a photo of the motor label. Keep the current at 0.5 A until then.
- The result of the coil pair check.
- The arm supply: measure it or replace it.
