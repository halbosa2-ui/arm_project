/*
  esp32_gripper_test.ino
  ----------------------
  Tests ONLY the gripper servo (PCA9685 channel 5) from an ESP32.
  Nothing else on the arm moves.

  Board:   ESP32 Dev Module (ESP32-WROOM-32 DevKit)
  Library: "Adafruit PWM Servo Driver Library" (Library Manager)

  Wiring (see esp32_pca_wiring.html):
    ESP32 3V3     -> PCA9685 VCC   (3.3 V, NOT 5 V / VIN)
    ESP32 GND     -> PCA9685 GND
    ESP32 GPIO21  -> PCA9685 SDA
    ESP32 GPIO22  -> PCA9685 SCL
    5.5 V supply  -> PCA9685 green screw terminal (V+ and GND)
    Gripper servo -> PCA9685 CH5 (brown GND, red V+, orange PWM)

  Serial Monitor: 115200 baud, line ending "Newline".

  Commands:
    o          open  (goes to the open angle, 60 by default)
    c          close (goes to the close angle, 100 by default)
    80         go to 80 degrees (any number, kept inside 20..120)
    +  / -     nudge 5 degrees
    t          test: open/close 3 times
    t 10       test: open/close 10 times
    so         save the current angle as the OPEN angle
    sc         save the current angle as the CLOSE angle
    off        stop pulses: the servo goes limp
    scan       look for the PCA9685 on I2C again
    h          show this help

  The servo stays limp at start-up. The first move jumps straight to its
  angle (the sketch can't know where the gripper is); after that every
  move is ramped at 1 degree per 15 ms.
*/

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>

// ---- Pins and addresses -------------------------------------------------
const int SDA_PIN = 21;
const int SCL_PIN = 22;
const uint8_t PCA_ADDR = 0x40;
const uint8_t GRIP_CH = 5;           // same channel as arm_controller.ino

// ---- Pulse range: same values as arm_controller.ino ---------------------
// ticks out of 4096 at 50 Hz: 110 ~ 0.54 ms (0 deg), 510 ~ 2.49 ms (180 deg)
const int PULSE_MIN = 110;
const int PULSE_MAX = 510;

// ---- Gripper limits: same as MIN_DEG[5] / MAX_DEG[5] in arm_controller --
const int GRIP_MIN = 20;
const int GRIP_MAX = 120;

// Starting values from arm.py (gripper_open / gripper_close). Use so / sc to tune.
int openDeg = 60;
int closeDeg = 100;

const int STEP_MS = 15;              // ramp speed: 1 degree per 15 ms
const int NUDGE = 5;

Adafruit_PWMServoDriver pwm(PCA_ADDR, Wire);

bool pcaOk = false;
int cur = -1;                        // -1 = position unknown (servo limp)

// -------------------------------------------------------------------------

bool findPca() {
  Wire.beginTransmission(PCA_ADDR);
  return Wire.endTransmission() == 0;
}

void scanBus() {
  Serial.println("Scanning I2C (SDA=GPIO21, SCL=GPIO22)...");
  int found = 0;
  for (uint8_t a = 1; a < 127; a++) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) {
      Serial.printf("  found 0x%02X%s\n", a,
                    a == PCA_ADDR ? "  <- PCA9685" : (a == 0x70 ? "  (PCA9685 all-call, normal)" : ""));
      found++;
    }
  }
  pcaOk = findPca();
  if (pcaOk) {
    Serial.println("PCA9685 OK.");
  } else {
    Serial.println("PCA9685 NOT found at 0x40. Check:");
    Serial.println("  - PCA VCC on ESP32 3V3 and PCA GND on ESP32 GND");
    Serial.println("  - SDA on GPIO21, SCL on GPIO22 (not swapped)");
    Serial.println("  - the A0..A5 address pads on the PCA are not bridged");
  }
}

int angleToTicks(int deg) {
  return PULSE_MIN + (long)deg * (PULSE_MAX - PULSE_MIN) / 180;
}

void writeAngle(int deg) {
  pwm.setPWM(GRIP_CH, 0, angleToTicks(deg));
}

void report(int deg) {
  int ticks = angleToTicks(deg);
  float us = ticks * 20000.0f / 4096.0f;
  Serial.printf("Gripper at %d deg  (%d ticks, %.0f us)\n", deg, ticks, us);
}

void moveTo(int target) {
  if (!pcaOk) {
    Serial.println("No PCA9685 found; not moving. Type scan after fixing the wiring.");
    return;
  }
  int clamped = constrain(target, GRIP_MIN, GRIP_MAX);
  if (clamped != target) {
    Serial.printf("%d is outside %d..%d; using %d\n", target, GRIP_MIN, GRIP_MAX, clamped);
  }
  target = clamped;

  if (cur < 0) {
    Serial.println("First move: jumping (position was unknown).");
    writeAngle(target);
    cur = target;
    delay(500);
  } else {
    int dir = target > cur ? 1 : -1;
    while (cur != target) {
      cur += dir;
      writeAngle(cur);
      delay(STEP_MS);
    }
  }
  report(cur);
}

void relax() {
  pwm.setPWM(GRIP_CH, 0, 4096);      // 4096 = fully off: no pulses
  Serial.println("Gripper off (limp).");
}

void testCycles(int n) {
  if (!pcaOk) { moveTo(0); return; }  // prints the "no PCA9685" message once
  if (n < 1) n = 1;
  if (n > 50) n = 50;
  Serial.printf("Testing %d cycles: open %d <-> close %d\n", n, openDeg, closeDeg);
  for (int i = 1; i <= n; i++) {
    Serial.printf("Cycle %d/%d\n", i, n);
    moveTo(openDeg);
    delay(700);
    moveTo(closeDeg);
    delay(700);
    if (Serial.available()) {         // any key stops the test
      while (Serial.available()) Serial.read();
      Serial.println("Stopped.");
      break;
    }
  }
  moveTo(openDeg);
}

void help() {
  Serial.println();
  Serial.println("=== ESP32 gripper test (PCA9685 CH5) ===");
  Serial.println("  o / c      open / close");
  Serial.println("  <number>   go to that angle (20..120)");
  Serial.println("  + / -      nudge 5 degrees");
  Serial.println("  t [n]      open/close n times (default 3), any key stops");
  Serial.println("  so / sc    save current angle as open / close");
  Serial.println("  off        servo limp");
  Serial.println("  scan       look for the PCA9685 again");
  Serial.printf ("  open=%d  close=%d  limits=%d..%d\n", openDeg, closeDeg, GRIP_MIN, GRIP_MAX);
  Serial.println();
}

void setup() {
  Serial.begin(115200);
  delay(800);                        // give the USB serial time to come up

  Wire.begin(SDA_PIN, SCL_PIN);
  scanBus();

  if (pcaOk) {
    pwm.begin();
    pwm.setOscillatorFrequency(27000000);
    pwm.setPWMFreq(50);
    delay(10);
    relax();                         // clear any pulse left from a previous run
  }
  help();
}

void loop() {
  if (!Serial.available()) return;
  String line = Serial.readStringUntil('\n');
  line.trim();
  line.toLowerCase();
  if (line.length() == 0) return;

  if (line == "o") {
    moveTo(openDeg);
  } else if (line == "c") {
    moveTo(closeDeg);
  } else if (line == "+" || line == "-") {
    if (cur < 0) { Serial.println("Position unknown: type o or an angle first."); return; }
    moveTo(cur + (line == "+" ? NUDGE : -NUDGE));
  } else if (line == "t" || line.startsWith("t ")) {
    int n = line.length() > 2 ? line.substring(2).toInt() : 3;
    testCycles(n);
  } else if (line == "so" || line == "sc") {
    if (cur < 0) { Serial.println("Move the gripper first."); return; }
    if (line == "so") openDeg = cur; else closeDeg = cur;
    Serial.printf("Saved: open=%d close=%d\n", openDeg, closeDeg);
    Serial.println("These reset on reboot. To keep them, put them in arm.py");
    Serial.println("(gripper_open / gripper_close) and in this sketch.");
  } else if (line == "off") {
    if (pcaOk) relax();
  } else if (line == "scan") {
    scanBus();
    if (pcaOk) {
      pwm.begin();
      pwm.setOscillatorFrequency(27000000);
      pwm.setPWMFreq(50);
      cur = -1;
    }
  } else if (line == "h" || line == "help" || line == "?") {
    help();
  } else if (isDigit(line[0])) {
    moveTo(line.toInt());
  } else {
    Serial.println("Unknown command. Type h for help.");
  }
}
