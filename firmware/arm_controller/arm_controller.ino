/*
  arm_controller.ino
  ------------------
  Controls 6 servos through a PCA9685 board, and receives text commands from the computer over USB.

  Commands (one line per command, port speed 115200):
    PING                      -> OK PONG
    MOVE <channel> <angle>    -> OK   then DONE on arrival
    POSE a0 a1 a2 a3 a4 a5    -> OK   then DONE on arrival
    SPEED <0.2..5>            -> degrees per step (higher = faster). Default 1.0
    HOME                      -> returns to the home pose
    STATE                     -> STATE a0 a1 a2 a3 a4 a5
    STOP                      -> stops the movement where it is

  Channels: 0 base, 1 shoulder, 2 elbow, 3 wrist (lift), 4 wrist (rotate), 5 gripper

  Important warning before the first run:
   - Power the servos from an external 5-6 V supply (not from the Arduino), and connect its GND to the Arduino's GND.
   - At power-up the servos jump straight to HOME_DEG. Start with the arm near that pose and free to move.
   - Adjust MIN_DEG and MAX_DEG after calibration so no joint hits its mechanical limit.
*/

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>

const uint8_t N = 6;
Adafruit_PWMServoDriver pwm = Adafruit_PWMServoDriver(0x40);

// Servo pulses in ticks (out of 4096 at 50 Hz): 110 ~ 0.54 ms, 510 ~ 2.49 ms
// If a servo shakes at the end of its range, narrow these two values a little.
const int PULSE_MIN = 110;
const int PULSE_MAX = 510;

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
  float t = deg / 180.0;
  uint16_t pulse = PULSE_MIN + (uint16_t)(t * (PULSE_MAX - PULSE_MIN));
  pwm.setPWM(ch, 0, pulse);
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
      len = 0;  // line too long: ignore it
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
  pwm.begin();
  pwm.setOscillatorFrequency(27000000);
  pwm.setPWMFreq(50);
  delay(10);
  for (uint8_t i = 0; i < N; i++) {
    cur[i] = tgt[i] = clampDeg(i, HOME_DEG[i]);
    writeServo(i, cur[i]);
  }
  Serial.println(F("READY"));
}

void loop() {
  readSerial();
  updateMotion();
}
