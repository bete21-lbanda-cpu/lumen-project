
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <WiFi.h>
#include <esp_wifi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <atomic>

#include "fy2025_city_south_data.h"
#include "led_wifi_config.h"

// ================= LCD CONFIGURATION =================

LiquidCrystal_I2C lcd(0x27, 20, 4);

size_t sequence = 0;
uint32_t lastDisplay = 0;

constexpr uint32_t DISPLAY_INTERVAL = 10000UL;

// ================= LED CONFIGURATION =================

constexpr uint8_t RED_LED = 5;
constexpr uint8_t YELLOW_LED = 6;
constexpr uint8_t GREEN_LED = 7;

enum LedState {
  STATUS_UNKNOWN,
  STATUS_HEALTHY,
  STATUS_WARNING,
  STATUS_FAULT
};

std::atomic<int> currentStatus{STATUS_UNKNOWN};
std::atomic<uint32_t> lastStatusResponse{0};

constexpr uint32_t POLL_INTERVAL = 3000UL;
constexpr uint32_t STATUS_EXPIRY = 15000UL;

uint32_t ledTestStart = 0;
bool ledTestComplete = false;

// ================= LED CONTROL =================

void setLeds(bool red, bool yellow, bool green) {
  digitalWrite(RED_LED, red ? HIGH : LOW);
  digitalWrite(YELLOW_LED, yellow ? HIGH : LOW);
  digitalWrite(GREEN_LED, green ? HIGH : LOW);
}

void updateLeds() {
  uint32_t now = millis();

  // Startup hardware self-test
  if (!ledTestComplete) {
    uint32_t elapsed = now - ledTestStart;

    if (elapsed < 5000UL) {
      setLeds(true, false, false);
    }
    else if (elapsed < 6000UL) {
      setLeds(false, true, false);
    }
    else if (elapsed < 7000UL) {
      setLeds(false, false, true);
    }
    else {
      ledTestComplete = true;
      Serial.println("LED startup test completed");
    }

    if (!ledTestComplete) return;
  }

  int state = currentStatus.load();
  uint32_t lastResponse = lastStatusResponse.load();

  // Never retain an old green state indefinitely
  if (lastResponse == 0 ||
      now - lastResponse > STATUS_EXPIRY) {
    state = STATUS_UNKNOWN;
  }

  switch (state) {
    case STATUS_HEALTHY:
      setLeds(false, false, true);
      break;

    case STATUS_WARNING:
      setLeds(false, true, false);
      break;

    case STATUS_FAULT:
      setLeds(true, false, false);
      break;

    default:
      // Blink yellow when status is unavailable
      setLeds(false, (now / 500UL) % 2 == 0, false);
      break;
  }
}

// ================= LCD REPLAY =================

void render() {
  int value = DEMAND_CENTI_MW[sequence];

  char reading[16];

  snprintf(
    reading,
    sizeof reading,
    "%02d.%02d MW",
    value / 100,
    value % 100
  );

  lcd.setCursor(6, 1);
  lcd.print(reading);

  Serial.printf(
    "Simulated meter index=%u historical=%s display=%s\n",
    (unsigned)sequence,
    SOURCE_TIMESTAMPS[sequence],
    reading
  );
}

// ================= NETWORK POLLING =================

void pollLedStatus() {
  if (WiFi.status() != WL_CONNECTED) {
    currentStatus.store(STATUS_UNKNOWN);
    return;
  }

  WiFiClient client;
  HTTPClient http;

  http.setConnectTimeout(1500);
  http.setTimeout(2000);

  if (!http.begin(client, LED_STATUS_URL)) {
    currentStatus.store(STATUS_UNKNOWN);
    Serial.println("LED status: HTTP initialization failed");
    http.end();
    return;
  }

  int httpCode = http.GET();

  if (httpCode == 200) {
    String payload = http.getString();

    JsonDocument doc;
    DeserializationError error =
        deserializeJson(doc, payload);

    if (!error) {
      const char* status = doc["status"] | "unknown";
      const char* reason = doc["reason"] | "";

      if (strcmp(status, "healthy") == 0) {
        currentStatus.store(STATUS_HEALTHY);
      }
      else if (strcmp(status, "warning") == 0) {
        currentStatus.store(STATUS_WARNING);
      }
      else if (strcmp(status, "fault") == 0) {
        currentStatus.store(STATUS_FAULT);
      }
      else {
        currentStatus.store(STATUS_UNKNOWN);
      }

      lastStatusResponse.store(millis());

      Serial.printf(
        "LUMEN LED status: %s | %s\n",
        status,
        reason
      );
    }
    else {
      currentStatus.store(STATUS_UNKNOWN);
      Serial.println("LED status: Invalid JSON");
    }
  }
  else {
    currentStatus.store(STATUS_UNKNOWN);

    Serial.printf(
      "LED status: HTTP error %d\n",
      httpCode
    );
  }

  http.end();
}

void onWiFiEvent(WiFiEvent_t event, WiFiEventInfo_t info) {
  if (event == ARDUINO_EVENT_WIFI_STA_DISCONNECTED) {
    Serial.printf("Wi-Fi disconnected: reason=%d status=%d heap=%u\n",
                  (int)info.wifi_sta_disconnected.reason,
                  (int)WiFi.status(), (unsigned)ESP.getFreeHeap());
  }
}

void scanNetworks() {
  Serial.println("Wi-Fi diagnostic: scanning networks (credentials hidden)");
  int count = WiFi.scanNetworks(false, true);
  Serial.printf("Wi-Fi diagnostic: scan_count=%d\n", count);
  for (int i = 0; i < count; ++i) {
    Serial.printf("Wi-Fi AP: %s channel=%d rssi=%d\n",
                  WiFi.SSID(i).c_str(), WiFi.channel(i), WiFi.RSSI(i));
  }
  WiFi.scanDelete();
}

// Independent background network task
void networkTask(void* parameter) {
  Serial.printf("Wi-Fi diagnostic: SSID length=%u password length=%u\n",
                (unsigned)strlen(LED_WIFI_SSID),
                (unsigned)strlen(LED_WIFI_PASSWORD));
  scanNetworks();
  WiFi.onEvent(onWiFiEvent, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);

  WiFi.begin(
    LED_WIFI_SSID,
    LED_WIFI_PASSWORD
  );

  Serial.println("LED Wi-Fi connection started");

  uint32_t lastReconnect = millis();
  bool previouslyConnected = false;

  for (;;) {
    if (WiFi.status() == WL_CONNECTED) {

      if (!previouslyConnected) {
        Serial.print("LED Wi-Fi connected. IP: ");
        Serial.println(WiFi.localIP());

        previouslyConnected = true;
      }

      pollLedStatus();
    }
    else {
      currentStatus.store(STATUS_UNKNOWN);
      previouslyConnected = false;

      if (millis() - lastReconnect >= 30000UL) {
        lastReconnect = millis();

       // printDisconnectReason();

        WiFi.disconnect();
        vTaskDelay(pdMS_TO_TICKS(500));

        WiFi.begin(
          LED_WIFI_SSID,
          LED_WIFI_PASSWORD
        );

        Serial.println("LED Wi-Fi retry started");
      }
    }

    vTaskDelay(pdMS_TO_TICKS(POLL_INTERVAL));
  }
}

// ================= SETUP =================

void setup() {
  Serial.begin(115200);

  digitalWrite(RED_LED, LOW);
  digitalWrite(YELLOW_LED, LOW);
  digitalWrite(GREEN_LED, LOW);

  pinMode(RED_LED, OUTPUT);
  pinMode(YELLOW_LED, OUTPUT);
  pinMode(GREEN_LED, OUTPUT);

  // Preserve original LCD initialization
  Wire.begin(8, 9);

  lcd.init();
  lcd.backlight();
  lcd.clear();

  lcd.setCursor(2, 0);
  lcd.print("ESCOM METER LOAD");

  render();
  lastDisplay = millis();

  ledTestStart = millis();

  // Network operations run separately from LCD replay
  BaseType_t result = xTaskCreate(
    networkTask,
    "LED_Network",
    8192,
    nullptr,
    1,
    nullptr
  );

  if (result != pdPASS) {
    Serial.println("ERROR: Network task creation failed");
  }
}

// ================= MAIN LOOP =================

void loop() {
  updateLeds();

  if (millis() - lastDisplay >= DISPLAY_INTERVAL) {
    sequence = (sequence + 1) % DATASET_COUNT;

    render();

    lastDisplay = millis();
  }

  delay(5);
}
