# ESP32-S3 HTTP client firmware

This is a separate client-only sketch. The stable synchronized-layout firmware is unchanged. It uses `WiFi.h` and `HTTPClient.h`; it does not use `WebServer`, `Preferences` or automatic reboot logic.

Install the **ArduinoJson** library (version 6.x or 7.x) through Arduino IDE Library Manager before compiling. The sketch uses it to parse responses without relying on JSON field order or whitespace.

Copy `http_client_config.example.h` to `http_client_config.h` and fill in the private SSID, password, Windows LAN base URL and device key. The private file is ignored by Git and values are not printed. The server URL should be reachable from the ESP32-S3, for example `http://192.168.x.x:8000`.

The client starts with sequence 0, shows the stable four-row layout and polls `/api/device/display/next` every five seconds with a three-second HTTP timeout. A 204 response means no pending command. A 200 command is accepted only when dataset ID, sequence range and exact embedded source timestamp match. Invalid commands are rejected without changing the LCD. A valid command updates only the measurement field, then posts the acknowledgement to `/api/device/display/ack` with session, command, dataset, timestamp, sequence, displayed value, boot ID and render counter.

Repeated session/command IDs are acknowledged idempotently. Wi-Fi loss leaves the last displayed value in place and does not advance automatically. The firmware does not create database rows and cannot work until the FastAPI endpoints exist.

Select **ESP32S3 Dev Module**, the actual ESP32-S3 COM port and 115200 baud. Compile and upload manually; this task does not upload firmware.
