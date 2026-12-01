#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <esp_system.h>
#include "fy2025_city_south_data.h"
#if __has_include("http_client_config.h")
#include "http_client_config.h"
#else
#define WIFI_SSID ""
#define WIFI_PASSWORD ""
#define LUMEN_BASE_URL ""
#define DEVICE_AUTH_KEY ""
#endif

constexpr int SDA_PIN = 8, SCL_PIN = 9;
constexpr unsigned long POLL_INTERVAL_MS = 5000;
constexpr uint16_t HTTP_TIMEOUT_MS = 3000;
LiquidCrystal_I2C lcd(0x27, 20, 4);
size_t currentSequence = 0;
uint32_t renderCounter = 0;
unsigned long lastPoll = 0;
String bootId;
String lastSession, lastCommand;
size_t lastCommandSequence = 0;
bool wifiStarted = false;

void printConnectionState(const char *where) {
  Serial.print("NET where="); Serial.print(where);
  Serial.print(" wifi_status="); Serial.print((int)WiFi.status());
  Serial.print(" local_ip="); Serial.print(WiFi.localIP());
  Serial.print(" server="); Serial.print(LUMEN_BASE_URL);
  Serial.print(" heap="); Serial.println(ESP.getFreeHeap());
}

String valueText(size_t index) {
  int32_t value = DEMAND_CENTI_MW[index];
  return String(value / 100) + "." + (value % 100 < 10 ? "0" : "") + String(value % 100);
}

String jsonString(const String &json, const char *key) {
  String marker = String("\"") + key + "\":\"";
  int start = json.indexOf(marker); if (start < 0) return "";
  start += marker.length(); int end = json.indexOf('"', start); if (end < 0) return "";
  return json.substring(start, end);
}

long jsonLong(const String &json, const char *key, bool &ok) {
  String marker = String("\"") + key + "\":";
  int start = json.indexOf(marker); if (start < 0) { ok = false; return 0; }
  start += marker.length(); while (start < (int)json.length() && (json[start] == ' ' || json[start] == '\t')) start++;
  int end = start; while (end < (int)json.length() && (isDigit(json[end]) || json[end] == '-')) end++;
  if (end == start) { ok = false; return 0; }
  ok = true; return json.substring(start, end).toInt();
}

void serialState(const char *event) {
  Serial.print("EVENT="); Serial.print(event); Serial.print(" dataset="); Serial.print(DATASET_ID);
  Serial.print(" sequence="); Serial.print(currentSequence); Serial.print(" timestamp="); Serial.print(SOURCE_TIMESTAMPS[currentSequence]);
  Serial.print(" value_mw="); Serial.print(valueText(currentSequence)); Serial.print(" render_counter="); Serial.print(renderCounter);
  Serial.print(" boot_id="); Serial.print(bootId); Serial.print(" heap="); Serial.println(ESP.getFreeHeap());
}

void renderSequence(size_t sequence) {
  currentSequence = sequence;
  lcd.setCursor(2, 0); lcd.print("ESCOM METER LOAD");
  lcd.setCursor(6, 1); lcd.print(valueText(sequence)); lcd.print(" MW");
  renderCounter++;
  serialState("rendered");
}

bool validateTimestamp(size_t sequence, const String &timestamp) {
  return timestamp == String(SOURCE_TIMESTAMPS[sequence]);
}

void acknowledge(const String &session, const String &command, size_t sequence) {
  Serial.print("ACK begin command="); Serial.print(command); Serial.print(" sequence="); Serial.println(sequence);
  if (!wifiStarted || WiFi.status() != WL_CONNECTED || strlen(LUMEN_BASE_URL) == 0) { Serial.println("ACK deferred: network unavailable; command remains pending"); return; }
  HTTPClient http; String url = String(LUMEN_BASE_URL) + "/api/device/display/ack";
  printConnectionState("ack");
  if (!http.begin(url)) { Serial.print("ACK begin failed error="); Serial.println(http.errorToString(-1)); http.end(); return; }
  http.setTimeout(HTTP_TIMEOUT_MS); http.addHeader("Content-Type", "application/json");
  if (strlen(DEVICE_AUTH_KEY) > 0) http.addHeader("X-Device-Key", DEVICE_AUTH_KEY);
  String body = "{\"session_id\":\"" + session + "\",\"command_id\":\"" + command + "\",\"dataset_id\":\"" + String(DATASET_ID) + "\",\"source_timestamp\":\"" + String(SOURCE_TIMESTAMPS[sequence]) + "\",\"sequence\":" + String(sequence) + ",\"displayed_mw\":\"" + valueText(sequence) + "\",\"boot_id\":\"" + bootId + "\",\"render_counter\":" + String(renderCounter) + ",\"status\":\"rendered\"}";
  int code = http.POST(body); Serial.print("ACK http="); Serial.print(code); Serial.print(" error="); Serial.println(http.errorToString(code));
  Serial.print("ACK heap="); Serial.println(ESP.getFreeHeap());
  http.end();
}

void pollCommand() {
  if (!wifiStarted || WiFi.status() != WL_CONNECTED || strlen(LUMEN_BASE_URL) == 0) { Serial.println("POLL skipped: network unavailable"); return; }
  HTTPClient http; String url = String(LUMEN_BASE_URL) + "/api/device/display/next";
  printConnectionState("poll");
  if (!http.begin(url)) { Serial.print("POLL begin failed error="); Serial.println(http.errorToString(-1)); http.end(); return; }
  http.setTimeout(HTTP_TIMEOUT_MS); if (strlen(DEVICE_AUTH_KEY) > 0) http.addHeader("X-Device-Key", DEVICE_AUTH_KEY);
  int code = http.GET();
  Serial.print("POLL http="); Serial.print(code); Serial.print(" error="); Serial.print(http.errorToString(code)); Serial.print(" heap="); Serial.println(ESP.getFreeHeap());
  if (code == 204) { Serial.println("POLL no pending command"); http.end(); return; }
  if (code != 200) { Serial.println("POLL request failed; pending command was not discarded"); http.end(); return; }
  String json = http.getString(); http.end();
  Serial.print("POLL command received bytes="); Serial.println(json.length());
  StaticJsonDocument<1024> document;
  DeserializationError parseError = deserializeJson(document, json);
  if (parseError) { Serial.print("POLL rejected invalid JSON error="); Serial.println(parseError.c_str()); return; }
  const char *datasetRaw = document["dataset_id"] | "";
  const char *sessionRaw = document["session_id"] | "";
  const char *commandRaw = document["command_id"] | "";
  const char *timestampRaw = document["source_timestamp"] | "";
  if (!document["sequence"].is<long>()) { Serial.println("POLL rejected missing/invalid sequence"); return; }
  long requested = document["sequence"].as<long>();
  String dataset = datasetRaw, session = sessionRaw, command = commandRaw, timestamp = timestampRaw;
  if (requested < 0 || requested >= DATASET_COUNT || dataset != DATASET_ID || session.isEmpty() || command.isEmpty() || timestamp.isEmpty() || !validateTimestamp((size_t)requested, timestamp)) { Serial.println("POLL rejected invalid command fields; LCD unchanged"); return; }
  Serial.print("POLL validated command="); Serial.print(command); Serial.print(" session="); Serial.print(session); Serial.print(" sequence="); Serial.println(requested);
  if (session == lastSession && command == lastCommand) { Serial.println("POLL duplicate command; re-sending acknowledgement"); acknowledge(session, command, lastCommandSequence); return; }
  lastSession = session; lastCommand = command;
  lastCommandSequence = (size_t)requested;
  renderSequence((size_t)requested);
  Serial.println("POLL command rendered; acknowledgement follows");
  acknowledge(session, command, (size_t)requested);
}

void setup() {
  Serial.begin(115200); delay(300); Wire.begin(SDA_PIN, SCL_PIN); lcd.init(); lcd.backlight(); lcd.clear();
  bootId = String(esp_random(), HEX) + String(esp_random(), HEX);
  renderSequence(0);
  if (strlen(WIFI_SSID) == 0 || strlen(WIFI_PASSWORD) == 0 || strlen(LUMEN_BASE_URL) == 0 || strlen(DEVICE_AUTH_KEY) == 0) {
    Serial.println("CONFIG ERROR: Wi-Fi, server URL and device key are required; network disabled");
    return;
  }
  WiFi.mode(WIFI_STA); WiFi.begin(WIFI_SSID, WIFI_PASSWORD); wifiStarted = true; Serial.println("WIFI begin nonblocking"); printConnectionState("startup");
}

void loop() {
  if (wifiStarted && millis() - lastPoll >= POLL_INTERVAL_MS) { lastPoll = millis(); pollCommand(); }
  if (wifiStarted) { static unsigned long report = 0; if (millis() - report > 3000) { report = millis(); printConnectionState("loop"); } }
}
