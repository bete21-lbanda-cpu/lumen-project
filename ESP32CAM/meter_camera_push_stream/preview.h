#pragma once
#include <atomic>
#include "esp_camera.h"
#include "esp_http_server.h"
#include "esp_heap_caps.h"

#if __has_include("stream_config.h")
#include "stream_config.h"
#else
#define STREAM_PREVIEW_KEY ""
#endif

constexpr size_t PREVIEW_CAP = 128 * 1024;
constexpr uint32_t PREVIEW_INTERVAL_MS = 1000;
constexpr uint32_t PREVIEW_COOLDOWN_MS = 15000;
static uint8_t *previewJpeg = nullptr;
static SemaphoreHandle_t previewLock;
static size_t previewSize = 0;
static uint32_t generation = 0;
static std::atomic<bool> previewActive{false};
static std::atomic<uint32_t> failureAt{0};
static httpd_handle_t previewServer = nullptr;

static void pausePreview() {
  const uint32_t now = millis();
  failureAt.store(now ? now : 1);
}

static bool previewPaused() {
  uint32_t since = failureAt.load();
  if (!since) return false;
  if (uint32_t(millis() - since) < PREVIEW_COOLDOWN_MS) return true;
  // Avoid an old pause timestamp becoming active again after millis wraps.
  return !failureAt.compare_exchange_strong(since, 0) && since != 0;
}

static esp_err_t previewReply(httpd_req_t *request, const char *status, const char *message) {
  httpd_resp_set_status(request, status);
  return httpd_resp_sendstr(request, message);
}

static bool previewAuthorized(httpd_req_t *request) {
  char key[65];
  const size_t length = strlen(STREAM_PREVIEW_KEY);
  if (httpd_req_get_hdr_value_str(request, "X-Preview-Key", key, sizeof(key)) != ESP_OK ||
      strlen(key) != length) return false;
  unsigned difference = 0;
  for (size_t i = 0; i < length; ++i) difference |= key[i] ^ STREAM_PREVIEW_KEY[i];
  return difference == 0;
}

static esp_err_t servePreview(httpd_req_t *request) {
  if (!previewAuthorized(request)) return previewReply(request, "401 Unauthorized", "Unauthorized");
  if (previewPaused()) return previewReply(request, "503 Service Unavailable", "Preview paused");
  if (previewActive.exchange(true)) return previewReply(request, "503 Service Unavailable", "Preview busy");
  Serial.println("MJPEG preview connected");
  httpd_resp_set_type(request, "multipart/x-mixed-replace; boundary=frame");
  httpd_resp_set_hdr(request, "Cache-Control", "no-store");
  uint32_t previous = 0;
  xSemaphoreTake(previewLock, portMAX_DELAY);
  previous = generation;
  xSemaphoreGive(previewLock);
  uint32_t lastSent = millis();
  esp_err_t status = ESP_OK;
  while (!previewPaused() && uint32_t(millis() - lastSent) < 5000) {
    if (xSemaphoreTake(previewLock, 0) == pdTRUE) {
      if (previous != generation) {
        char header[100];
        snprintf(header, sizeof(header), "--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n",
                 static_cast<unsigned>(previewSize));
        status = httpd_resp_send_chunk(request, header, HTTPD_RESP_USE_STRLEN);
        if (status == ESP_OK) status = httpd_resp_send_chunk(request, reinterpret_cast<char *>(previewJpeg), previewSize);
        if (status == ESP_OK) status = httpd_resp_send_chunk(request, "\r\n", 2);
        previous = generation;
        lastSent = millis();
      }
      xSemaphoreGive(previewLock);
    }
    if (status != ESP_OK) break;
    vTaskDelay(pdMS_TO_TICKS(40));
  }
  previewActive.store(false);
  Serial.println("MJPEG preview disconnected");
  if (status == ESP_OK) status = httpd_resp_send_chunk(request, nullptr, 0);
  return status;
}

static void startPreviewServer() {
  const size_t length = strlen(STREAM_PREVIEW_KEY);
  if (length < 32 || length > 64) {
    Serial.println("MJPEG preview disabled (configure a separate 32–64 character key)");
    return;
  }
  previewJpeg = static_cast<uint8_t *>(heap_caps_malloc(PREVIEW_CAP, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
  previewLock = xSemaphoreCreateMutex();
  httpd_config_t config = HTTPD_DEFAULT_CONFIG();
  config.server_port = 81;
  config.max_open_sockets = 1;
  config.send_wait_timeout = 1;
  config.recv_wait_timeout = 2;
  config.task_priority = tskIDLE_PRIORITY + 1;
  httpd_uri_t endpoint = {};
  endpoint.uri = "/stream";
  endpoint.method = HTTP_GET;
  endpoint.handler = servePreview;
  if (!previewJpeg || !previewLock || httpd_start(&previewServer, &config) != ESP_OK ||
      httpd_register_uri_handler(previewServer, &endpoint) != ESP_OK) {
    if (previewServer) httpd_stop(previewServer);
    if (previewLock) vSemaphoreDelete(previewLock);
    free(previewJpeg);
    Serial.println("MJPEG preview unavailable; push continues");
    return;
  }
  Serial.printf("MJPEG preview ready :81; free PSRAM=%u\n", static_cast<unsigned>(ESP.getFreePsram()));
}

// Called only from the same loop that owns push captures. The stream task never
// borrows a camera buffer, and a slow client can only drop optional previews.
static void capturePreviewIfDue(uint32_t lastUpload) {
  static uint32_t lastPreview = 0;
  const auto now = millis();
  if (!previewActive.load() || previewPaused() || now - lastPreview < PREVIEW_INTERVAL_MS ||
      WiFi.status() != WL_CONNECTED || CAPTURE_INTERVAL_MS <= 350 ||
      now - lastUpload >= CAPTURE_INTERVAL_MS - 350) return;
  if (xSemaphoreTake(previewLock, 0) != pdTRUE) return;
  lastPreview = now;
  camera_fb_t *frame = esp_camera_fb_get();
  if (frame) {
    if (frame->format == PIXFORMAT_JPEG && frame->len <= PREVIEW_CAP) {
      memcpy(previewJpeg, frame->buf, frame->len);
      previewSize = frame->len;
      ++generation;
    }
    esp_camera_fb_return(frame);
  }
  xSemaphoreGive(previewLock);
}
