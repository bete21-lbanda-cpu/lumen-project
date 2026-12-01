from app.ocr.ocr_processor import extract_meter_reading


IMAGE_PATH = "data/ocr_test/meter.jpg"


reading = extract_meter_reading(IMAGE_PATH)

print()
print("==============================")
print("OCR TEST RESULT")
print("==============================")
print(f"Detected reading: {reading:.2f} MW")
print("==============================")