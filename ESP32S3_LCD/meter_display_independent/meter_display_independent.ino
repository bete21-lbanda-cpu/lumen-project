#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include "fy2025_city_south_data.h"

LiquidCrystal_I2C lcd(0x27, 20, 4);
size_t sequence = 0;
uint32_t lastDisplay = 0;

void render() {
  int value = DEMAND_CENTI_MW[sequence];
  char reading[16];
  snprintf(reading, sizeof reading, "%02d.%02d MW", value / 100, value % 100);
  lcd.setCursor(6, 1);
  lcd.print(reading);
  Serial.printf("Simulated meter index=%u historical=%s display=%s\n",
                (unsigned)sequence, SOURCE_TIMESTAMPS[sequence], reading);
}

void setup() {
  Serial.begin(115200);
  Wire.begin(8, 9);
  lcd.init();
  lcd.backlight();
  lcd.clear();
  lcd.setCursor(2, 0);
  lcd.print("ESCOM METER LOAD");
  render();
  lastDisplay = millis();
}

void loop() {
  if (millis() - lastDisplay >= 10000UL) {
    sequence = (sequence + 1) % DATASET_COUNT;
    render();
    lastDisplay = millis();
  }
}
