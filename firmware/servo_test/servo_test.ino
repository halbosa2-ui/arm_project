/*
  servo_test.ino
  --------------
  Tests the servos (MG996R) one at a time, and centres them at 90 degrees before the arm is assembled.
  No servo moves until you command it, to limit current draw and surprises.

  Commands in the Serial Monitor (115200 baud, choose "Newline" as the line ending):
    <channel> <angle>   example:  0 90      (channel 0..5, angle 0..180)
    c                   centre all servos at 90 (started one after another, one second apart)
    off <channel>       release a servo (it goes limp)

  Signal pins (orange/yellow wire) by channel:
    0 -> D3 , 1 -> D5 , 2 -> D6 , 3 -> D9 , 4 -> D10 , 5 -> D11

  Safe wiring:
   - Each servo's red wire to + of the external supply (4.8 to 6 V), not to the Arduino's 5V.
   - The brown wire to - of the supply, and also to the Arduino's GND (a common ground is required).
   - Test one servo first, and do not hold it stuck by hand or at its mechanical limit (it heats up and burns).
*/

#include <Arduino.h>
#include <Servo.h>

const uint8_t N = 6;
const uint8_t PINS[N] = {3, 5, 6, 9, 10, 11};

// Pulse width in microseconds. These are conservative values for the MG996R; widen them carefully after testing.
const int US_MIN = 600;
const int US_MAX = 2400;

Servo servos[N];
bool attached[N] = {false, false, false, false, false, false};

void writeDeg(uint8_t ch, int deg) {
  deg = constrain(deg, 0, 180);
  int us = US_MIN + (long)deg * (US_MAX - US_MIN) / 180;
  if (!attached[ch]) {
    servos[ch].attach(PINS[ch]);
    attached[ch] = true;
  }
  servos[ch].writeMicroseconds(us);
}

void setup() {
  Serial.begin(115200);
  Serial.println(F("servo_test ready. Examples:  0 90   |   c   |   off 0"));
}

void loop() {
  if (!Serial.available()) return;
  String line = Serial.readStringUntil('\n');
  line.trim();
  if (line.length() == 0) return;

  if (line == "c") {
    for (uint8_t i = 0; i < N; i++) {
      writeDeg(i, 90);
      Serial.print(F("Centred servo "));
      Serial.println(i);
      delay(1000);  // one after another so the voltage does not collapse
    }
    return;
  }

  if (line.startsWith("off")) {
    int ch = line.substring(3).toInt();
    if (ch >= 0 && ch < N && attached[ch]) {
      servos[ch].detach();
      attached[ch] = false;
      Serial.println(F("OK off"));
    }
    return;
  }

  int sp = line.indexOf(' ');
  if (sp < 0 || !isDigit(line[0])) {
    Serial.println(F("Invalid format. Example: 0 90"));
    return;
  }
  int ch = line.substring(0, sp).toInt();
  int deg = line.substring(sp + 1).toInt();
  if (ch < 0 || ch >= N) {
    Serial.println(F("Channel must be 0..5"));
    return;
  }
  writeDeg(ch, deg);
  Serial.print(F("Channel "));
  Serial.print(ch);
  Serial.print(F(" -> "));
  Serial.println(constrain(deg, 0, 180));
}
