/*
  arm_controller.ino
  ------------------
  يتحكم بـ 6 سيرفو عبر لوحة PCA9685، ويستقبل أوامر نصية من الحاسوب عبر USB.

  الأوامر (سطر واحد لكل أمر، سرعة المنفذ 115200):
    PING                      -> OK PONG
    MOVE <قناة> <زاوية>        -> OK   ثم DONE عند الوصول
    POSE a0 a1 a2 a3 a4 a5    -> OK   ثم DONE عند الوصول
    SPEED <1..5>              -> درجات لكل خطوة (أكبر = أسرع). الافتراضي 1.0
    HOME                      -> يعود للوضع الأساسي
    STATE                     -> STATE a0 a1 a2 a3 a4 a5
    STOP                      -> يوقف الحركة في مكانها

  القنوات: 0 القاعدة، 1 الكتف، 2 الكوع، 3 رسغ (رفع)، 4 رسغ (دوران)، 5 المقبض

  تحذير مهم قبل أول تشغيل:
   - غذِّ السيرفو من مصدر خارجي 5-6V (لا من الأردوينو)، ووصّل الأرضي (GND) مع الأردوينو.
   - عند التشغيل تقفز السيرفو إلى HOME_DEG فوراً. ابدأ والذراع في وضع قريب منه وحرّة الحركة.
   - عدّل MIN_DEG و MAX_DEG بعد المعايرة حتى لا يصطدم أي مفصل بحدّه الميكانيكي.
*/

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>

const uint8_t N = 6;
Adafruit_PWMServoDriver pwm = Adafruit_PWMServoDriver(0x40);

// نبضات السيرفو بوحدة ticks (من 4096 عند 50Hz): 110 ~ 0.54ms ، 510 ~ 2.49ms
// إن اهتز السيرفو عند طرف المدى، ضيّق القيمتين قليلاً.
const int PULSE_MIN = 110;
const int PULSE_MAX = 510;

// حدود الأمان لكل مفصل بالدرجات (عدّلها بعد المعايرة)
const int MIN_DEG[N]  = {  0,  15,   0,   0,   0,  20 };
const int MAX_DEG[N]  = {180, 165, 180, 180, 180, 120 };
const int HOME_DEG[N] = { 90,  90,  90,  90,  90,  60 };

float cur[N];
float tgt[N];
float stepDeg = 1.0;          // درجات لكل خطوة، والخطوة كل 15 ملّي ثانية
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
      len = 0;  // سطر أطول من اللازم: تجاهله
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
