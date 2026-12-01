#include <WiFi.h>
#include <HTTPClient.h>
#include "esp_camera.h"
#include "esp_timer.h"
#if __has_include("camera_config.h")
#include "camera_config.h"
#else
#include "camera_config.example.h"
#endif
#include "preview.h"

#define STAGE2A_PROFILE 3
#define PWDN_GPIO_NUM     32
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM      0
#define SIOD_GPIO_NUM     26
#define SIOC_GPIO_NUM     27

#define Y9_GPIO_NUM       35
#define Y8_GPIO_NUM       34
#define Y7_GPIO_NUM       39
#define Y6_GPIO_NUM       36
#define Y5_GPIO_NUM       21
#define Y4_GPIO_NUM       19
#define Y3_GPIO_NUM       18
#define Y2_GPIO_NUM        5

#define VSYNC_GPIO_NUM    25
#define HREF_GPIO_NUM     23
#define PCLK_GPIO_NUM     22


//==================================================
// Camera Initialization
//==================================================

bool initCamera()
{
    camera_config_t config = {};

    config.ledc_channel = LEDC_CHANNEL_0;
    config.ledc_timer   = LEDC_TIMER_0;

    config.pin_d0 = Y2_GPIO_NUM;
    config.pin_d1 = Y3_GPIO_NUM;
    config.pin_d2 = Y4_GPIO_NUM;
    config.pin_d3 = Y5_GPIO_NUM;
    config.pin_d4 = Y6_GPIO_NUM;
    config.pin_d5 = Y7_GPIO_NUM;
    config.pin_d6 = Y8_GPIO_NUM;
    config.pin_d7 = Y9_GPIO_NUM;

    config.pin_xclk = XCLK_GPIO_NUM;
    config.pin_pclk = PCLK_GPIO_NUM;
    config.pin_vsync = VSYNC_GPIO_NUM;
    config.pin_href = HREF_GPIO_NUM;

    config.pin_sscb_sda = SIOD_GPIO_NUM;
    config.pin_sscb_scl = SIOC_GPIO_NUM;

    config.pin_pwdn = PWDN_GPIO_NUM;
    config.pin_reset = RESET_GPIO_NUM;

    config.xclk_freq_hz = 20000000;

    config.pixel_format = PIXFORMAT_JPEG;

    if(psramFound())
    {
        config.frame_size = FRAMESIZE_SVGA;
        config.jpeg_quality = 10;
        config.fb_count = 2;
        config.grab_mode = CAMERA_GRAB_LATEST;
        config.fb_location = CAMERA_FB_IN_PSRAM;
    }
    else
    {
        config.frame_size = FRAMESIZE_QVGA;
        config.jpeg_quality = 12;
        config.fb_count = 1;
        config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
        config.fb_location = CAMERA_FB_IN_DRAM;
    }

esp_err_t err = esp_camera_init(&config);

if(err != ESP_OK)
{
    Serial.printf("Camera Init Failed (0x%x)\n", err);
    return false;
}

Serial.println("Camera initialized successfully.");

//====================================================
// Camera Image Settings
//====================================================

sensor_t *s = esp_camera_sensor_get();

// Orientation
s->set_vflip(s, 0);      // Flip vertically
s->set_hmirror(s, 1);    // Mirror horizontally

//----------------------------------------------------
// Image Quality
//----------------------------------------------------
s->set_brightness(s, -2);      // Range: -2 to 2
s->set_contrast(s, 2);         // Range: -2 to 2
s->set_saturation(s, -2);      // Reduce colour noise
s->set_sharpness(s, 2);        // Sharpen characters

//----------------------------------------------------
// White Balance
//----------------------------------------------------
s->set_whitebal(s, 1);
s->set_awb_gain(s, 1);

//----------------------------------------------------
// Gain (Manual)
//----------------------------------------------------
s->set_gain_ctrl(s, 0);        // Disable Auto Gain
s->set_agc_gain(s, 2);         // Low gain (0–30)

//----------------------------------------------------
// Exposure (Manual)
//----------------------------------------------------
s->set_exposure_ctrl(s, 0);    // Disable Auto Exposure
s->set_aec_value(s, 120);      // Try 80, 120 or 180

//----------------------------------------------------
// Image Effects
//----------------------------------------------------
s->set_special_effect(s, 0);   // Normal
s->set_lenc(s, 1);             // Lens correction
s->set_dcw(s, 1);              // Downsize correction
s->set_bpc(s, 1);              // Bad pixel correction
s->set_wpc(s, 1);              // White pixel correction

//====================================================
// Stage 2A single-variable experiment
//====================================================
// The baseline above remains identical to the original sketch. Do not enable
// multiple profiles together; each profile changes one automatic control.
#if STAGE2A_PROFILE == 1
    s->set_awb_gain(s, 0);     // Test AWB controller gain only
    Serial.println("Stage2A profile 1: AWB gain OFF");
#elif STAGE2A_PROFILE == 2
    s->set_whitebal(s, 0);     // Test automatic white balance only
    Serial.println("Stage2A profile 2: white balance OFF");
#elif STAGE2A_PROFILE == 3
    s->set_gain_ctrl(s, 1);    // Test automatic gain only
    Serial.println("Stage2A profile 3: AGC ON");
#elif STAGE2A_PROFILE == 4
    s->set_exposure_ctrl(s, 1); // Test automatic exposure only
    Serial.println("Stage2A profile 4: AEC ON");
#elif STAGE2A_PROFILE == 5
    s->set_gainceiling(s, GAINCEILING_2X); // Ceiling only; AGC remains baseline OFF
    Serial.println("Stage2A profile 5: gain ceiling 2x");
#else
    Serial.println("Stage2A profile 0: original baseline controls");
#endif

Serial.println("Camera Ready.");

return true;
}

char bootId[33];
uint32_t sequence = 0;
uint32_t lastAttempt = 0;
bool ready = false;

void setup() {
  Serial.begin(115200);
  if (!psramFound() || !initCamera()) {
    Serial.println("SVGA camera unavailable");
    return;
  }
  if (!*CAMERA_SSID || !*CAMERA_KEY || !*UPLOAD_URL || !*CAMERA_ID) {
    Serial.println("Configure camera_config.h before upload");
    return;
  }
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(CAMERA_SSID, CAMERA_PASSWORD);
  snprintf(bootId, sizeof(bootId), "%08lx%08lx%08lx%08lx",
           (unsigned long)esp_random(), (unsigned long)esp_random(),
           (unsigned long)esp_random(), (unsigned long)esp_random());
  ready = true;
  startPreviewServer();
}

void loop() {
  if (!ready) { delay(5); return; }
  if (millis() - lastAttempt < CAPTURE_INTERVAL_MS) {
    capturePreviewIfDue(lastAttempt);
    delay(5);
    return;
  }
  lastAttempt = millis();
  if (WiFi.status() != WL_CONNECTED) { pausePreview(); Serial.println("Capture skipped: offline"); return; }
  camera_fb_t *frame = esp_camera_fb_get();
  if (!frame) { pausePreview(); Serial.println("Camera returned no frame"); return; }
  const uint32_t id = ++sequence;
  const int64_t frameMs = int64_t(frame->timestamp.tv_sec) * 1000 + frame->timestamp.tv_usec / 1000;
  HTTPClient http;
  if (http.begin(UPLOAD_URL)) {
    http.setConnectTimeout(CONNECT_TIMEOUT_MS);
    http.setTimeout(RESPONSE_TIMEOUT_MS);
    http.addHeader("Content-Type", "image/jpeg");
    http.addHeader("X-Device-Key", CAMERA_KEY);
    http.addHeader("X-Device-ID", CAMERA_ID);
    http.addHeader("X-Boot-ID", bootId);
    http.addHeader("X-Capture-Seq", String(id));
    http.addHeader("X-Uptime-Ms", String((long long)frameMs));
    int code = http.POST(frame->buf, frame->len);
    if (code != 202 && code != 200) pausePreview();
    Serial.printf("seq=%lu HTTP=%d %s\n", (unsigned long)id, code,
                  code == 202 || code == 200 ? "receipt confirmed" : "upload unconfirmed");
  } else { pausePreview(); Serial.printf("seq=%lu invalid upload URL\n", (unsigned long)id); }
  http.end();
  esp_camera_fb_return(frame);
}
