/*
  i2c_scan.ino
  Checks whether the Uno can see the PCA9685 over I2C (SDA=A4, SCL=A5).
  Serial Monitor at 115200. Expected result: "Found 0x40" (and maybe 0x70, which is normal).
*/

#include <Wire.h>

void setup() {
  Serial.begin(115200);
  Wire.begin();
  delay(500);
}

void loop() {
  Serial.println(F("Scanning..."));
  int found = 0;
  for (uint8_t addr = 1; addr < 127; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      Serial.print(F("Found 0x"));
      if (addr < 16) Serial.print('0');
      Serial.println(addr, HEX);
      found++;
    }
  }
  if (found == 0) Serial.println(F("Nothing found: check VCC, GND, SDA->A4, SCL->A5"));
  Serial.println();
  delay(3000);
}
