/*
  servo_test.ino
  --------------
  اختبار السيرفو (MG996R) واحداً واحداً، وتوسيطها على 90 درجة قبل تركيب الذراع.
  لا يعمل أي سيرفو حتى تأمره، لتقليل سحب التيار والمفاجآت.

  الأوامر عبر Serial Monitor (سرعة 115200، واختر "Newline" في نهاية السطر):
    <قناة> <زاوية>     مثال:  0 90      (القناة 0..5، الزاوية 0..180)
    c                  وسّط كل السيرفوهات على 90 (شغّلها واحداً بعد الآخر بفاصل ثانية)
    off <قناة>         افصل سيرفو (يرتخي)

  أطراف الإشارة (السلك البرتقالي/الأصفر) حسب القناة:
    0 -> D3 , 1 -> D5 , 2 -> D6 , 3 -> D9 , 4 -> D10 , 5 -> D11

  التوصيل الآمن:
   - السلك الأحمر لكل سيرفو إلى + مصدر الطاقة الخارجي (4.8 إلى 6V)، لا إلى 5V الأردوينو.
   - السلك البني إلى - المصدر، وأيضاً إلى GND الأردوينو (أرضي مشترك ضروري).
   - اختبر سيرفو واحداً أولاً، ولا تُبقِه محجوزاً بيدك أو عند الحد الميكانيكي (يسخن ويحترق).
*/

#include <Arduino.h>
#include <Servo.h>

const uint8_t N = 6;
const uint8_t PINS[N] = {3, 5, 6, 9, 10, 11};

// عرض النبضة بالميكروثانية. هذه قيم متحفظة لـ MG996R؛ وسّعها بحذر بعد الاختبار.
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
  Serial.println(F("servo_test جاهز. أمثلة:  0 90   |   c   |   off 0"));
}

void loop() {
  if (!Serial.available()) return;
  String line = Serial.readStringUntil('\n');
  line.trim();
  if (line.length() == 0) return;

  if (line == "c") {
    for (uint8_t i = 0; i < N; i++) {
      writeDeg(i, 90);
      Serial.print(F("وُسّط السيرفو "));
      Serial.println(i);
      delay(1000);  // واحداً بعد الآخر حتى لا ينهار الجهد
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
    Serial.println(F("صيغة غير صحيحة. مثال: 0 90"));
    return;
  }
  int ch = line.substring(0, sp).toInt();
  int deg = line.substring(sp + 1).toInt();
  if (ch < 0 || ch >= N) {
    Serial.println(F("القناة يجب أن تكون 0..5"));
    return;
  }
  writeDeg(ch, deg);
  Serial.print(F("قناة "));
  Serial.print(ch);
  Serial.print(F(" -> "));
  Serial.println(constrain(deg, 0, 180));
}
