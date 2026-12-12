/*
  arm_controller_direct.ino
  -------------------------
  Version without the PCA9685: drives 6 servos (MG996R) directly from the Arduino pins with the Servo library.
  It uses exactly the same text protocol, so the Python code (arm.py, teach.py, main.py) works unchanged.

  Commands (one line per command, speed 115200):
    PING | MOVE <channel> <angle> | POSE a0..a5 | SPEED <0.2..5> | HOME | STATE | STOP

  Channels and signal pins:
    0 base D3 | 1 shoulder D5 | 2 elbow D6 | 3 wrist lift D9 | 4 wrist rotate D10 | 5 gripper D11

  Power warnings (very important):
   - An MG996R draws about 0.5 to 0.9 A while moving, and up to 2.5 A when it is forced to stop.
     Never power it from the Arduino's 5V. Use an external 4.8 to 6 V supply, preferably 3 A or more for all six.
   - Connect the supply's ground (-) to the Arduino's GND.
   - At power-up the servos jump to HOME_DEG. Start with the arm near the home pose and free to move.
   - The first time, run everything with no load and at a slow speed (SPEED 0.5).
*/

#include <Arduino.h>
#include <Servo.h>

const uint8_t N = 6;
const uint8_t PINS[N] = {3, 5, 6, 9, 10, 11};
Servo servos[N];

// Conservative MG996R pulses in microseconds (adjust them after testing)
const int US_MIN = 600;
const int US_MAX = 2400;

// Safety limits for each joint in degrees (adjust them after calibration)
const int MIN_DEG[N]  = {  0,  15,   0,   0,   0,  20 };
const int MAX_DEG[N]  = {180, 165, 180, 180, 180, 120 };
const int HOME_DEG[N] = { 90,  90,  90,  90,  90,  60 };

float cur[N];
float tgt[N];
float stepDeg = 1.0;          // degrees per step, one step every 15 ms
bool moving = false;
unsigned long lastStep = 0;

char buf[96];
uint8_t len = 0;

float clampDeg(uint8_t ch, float d) {
  if (d < MIN_DEG[ch]) return MIN_DEG[ch];
  if (d > MAX_DEG[ch]) return MAX_DEG[ch];
  return d;
}

void writeServo(uint8_t ch, float deg) {
  int us = US_MIN + (int)(deg / 180.0 * (US_MAX - US_MIN));
  servos[ch].writeMicroseconds(us);
}

void setTarget(uint8_t ch, float d) {
  tgt[ch] = clampDeg(ch, d);
}

void err(const char* msg) {
  Serial.print(F("ERR "));
  Serial.println(msg);
}

void handle(char* line) {
  char* cmd = strtok(line, " ");
  if (!cmd) return;
  for (char* p = cmd; *p; p++) *p = toupper(*p);

  if (!strcmp(cmd, "PING")) {
    Serial.println(F("OK PONG"));

  } else if (!strcmp(cmd, "MOVE")) {
    char* a = strtok(NULL, " ");
    char* b = strtok(NULL, " ");
    if (!a || !b) { err("usage: MOVE ch deg"); return; }
    int ch = atoi(a);
    if (ch < 0 || ch >= N) { err("bad channel"); return; }
    setTarget(ch, atof(b));
    moving = true;
    Serial.println(F("OK"));

  } else if (!strcmp(cmd, "POSE")) {
    float v[N];
    for (uint8_t i = 0; i < N; i++) {
      char* t = strtok(NULL, " ");
      if (!t) { err("POSE needs 6 values"); return; }
      v[i] = atof(t);
    }
    for (uint8_t i = 0; i < N; i++) setTarget(i, v[i]);
    moving = true;
    Serial.println(F("OK"));

  } else if (!strcmp(cmd, "SPEED")) {
    char* a = strtok(NULL, " ");
    if (!a) { err("usage: SPEED v"); return; }
    float v = atof(a);
    if (v < 0.2) v = 0.2;
    if (v > 5.0) v = 5.0;
    stepDeg = v;
    Serial.println(F("OK"));

  } else if (!strcmp(cmd, "HOME")) {
    for (uint8_t i = 0; i < N; i++) setTarget(i, HOME_DEG[i]);
    moving = true;
    Serial.println(F("OK"));

  } else if (!strcmp(cmd, "STATE")) {
    Serial.print(F("STATE"));
    for (uint8_t i = 0; i < N; i++) {
      Serial.print(' ');
      Serial.print(cur[i], 1);
    }
    Serial.println();

  } else if (!strcmp(cmd, "STOP")) {
    for (uint8_t i = 0; i < N; i++) tgt[i] = cur[i];
    Serial.println(F("OK"));
    if (moving) {
      moving = false;
      Serial.println(F("DONE"));
    }

  } else {
    err("unknown command");
  }
}

void readSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (len > 0) {
        buf[len] = 0;
        handle(buf);
        len = 0;
      }
    } else if (len < sizeof(buf) - 1) {
      buf[len++] = c;
    } else {
      len = 0;
    }
  }
}

void updateMotion() {
  if (!moving) return;
  unsigned long now = millis();
  if (now - lastStep < 15) return;
  lastStep = now;

  bool any = false;
  for (uint8_t i = 0; i < N; i++) {
    float d = tgt[i] - cur[i];
    if (fabsf(d) > 0.01) {
      any = true;
      if (fabsf(d) <= stepDeg) cur[i] = tgt[i];
      else cur[i] += (d > 0 ? stepDeg : -stepDeg);
      writeServo(i, cur[i]);
    }
  }
  if (!any) {
    moving = false;
    Serial.println(F("DONE"));
  }
}

void setup() {
  Serial.begin(115200);
  // Start the servos one after another with a short gap so the supply voltage does not drop at power-up
  for (uint8_t i = 0; i < N; i++) {
    cur[i] = tgt[i] = clampDeg(i, HOME_DEG[i]);
    servos[i].attach(PINS[i]);
    writeServo(i, cur[i]);
    delay(300);
  }
  Serial.println(F("READY"));
}

void loop() {
  readSerial();
  updateMotion();
}
