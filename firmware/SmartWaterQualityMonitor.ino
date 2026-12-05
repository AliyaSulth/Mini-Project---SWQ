#include <WiFi.h>
#include <HTTPClient.h>
#include <algorithm>

const char* WIFI_SSID = "REDMI Note 17 Pro 5G";
const char* WIFI_PASSWORD = "123456789";
const char* SERVER_URL = "http://192.168.1.113:5000/api/readings";

constexpr uint8_t TDS_PIN = 34;
constexpr uint8_t PH_PIN = 35;
constexpr bool USE_PH_SENSOR = false;

constexpr uint8_t SAMPLE_COUNT = 30;
constexpr unsigned long SAMPLE_INTERVAL_MS = 20;
constexpr unsigned long MEASUREMENT_INTERVAL_MS = 5000;
constexpr unsigned long WIFI_RECONNECT_INTERVAL_MS = 10000;
constexpr float ADC_REFERENCE_VOLTAGE = 3.3f;
constexpr float ADC_MAX_COUNT = 4095.0f;
constexpr float WATER_TEMPERATURE_C = 25.0f;

// Replace these example voltages with values measured during pH sensor calibration.
constexpr float PH_VOLTAGE_AT_PH7 = 2.50f;
constexpr float PH_VOLTAGE_AT_PH4 = 3.00f;

uint16_t tdsSamples[SAMPLE_COUNT];
uint8_t sampleIndex = 0;
bool sampling = false;
bool hasStartedMeasurement = false;
unsigned long lastMeasurementStartedAt = 0;
unsigned long lastSampleAt = 0;
unsigned long lastWifiReconnectAt = 0;

void maintainWiFi() {
  if (WiFi.status() == WL_CONNECTED) {
    return;
  }

  const unsigned long now = millis();
  if (now - lastWifiReconnectAt >= WIFI_RECONNECT_INTERVAL_MS) {
    lastWifiReconnectAt = now;
    Serial.println("Wi-Fi disconnected; attempting reconnect");
    WiFi.reconnect();
  }
}

float readPh() {
  if (!USE_PH_SENSOR) {
    return 7.2f;
  }

  const float voltage = analogRead(PH_PIN) * (ADC_REFERENCE_VOLTAGE / ADC_MAX_COUNT);
  const float ph = 7.0f + (voltage - PH_VOLTAGE_AT_PH7) *
                              (4.0f - 7.0f) /
                              (PH_VOLTAGE_AT_PH4 - PH_VOLTAGE_AT_PH7);
  return constrain(ph, 0.0f, 14.0f);
}

float calculateTds(uint16_t medianAdc, float& voltage) {
  voltage = medianAdc * (ADC_REFERENCE_VOLTAGE / ADC_MAX_COUNT);

  const float compensationCoefficient =
      1.0f + 0.02f * (WATER_TEMPERATURE_C - 25.0f);
  const float compensatedVoltage = voltage / compensationCoefficient;
  const float voltageSquared = compensatedVoltage * compensatedVoltage;
  const float tds = (133.42f * voltageSquared * compensatedVoltage -
                     255.86f * voltageSquared +
                     857.39f * compensatedVoltage) * 0.5f;

  return tds < 0.0f ? 0.0f : tds;
}

void sendReading(float voltage, float tds, float ph) {
  char payload[64];
  snprintf(payload, sizeof(payload), "{\"tds\": %.2f, \"ph\": %.2f}", tds, ph);

  int httpStatus = -1;
  String response;

  if (WiFi.status() == WL_CONNECTED) {
    WiFiClient client;
    HTTPClient http;
    http.setTimeout(3000);

    if (http.begin(client, SERVER_URL)) {
      http.addHeader("Content-Type", "application/json");
      httpStatus = http.POST(reinterpret_cast<uint8_t*>(payload), strlen(payload));
      response = httpStatus > 0 ? http.getString() : http.errorToString(httpStatus);
      http.end();
    } else {
      response = "Unable to start HTTP connection";
    }
  } else {
    response = "Not sent: Wi-Fi disconnected";
  }

  Serial.printf("Raw voltage: %.3f V\n", voltage);
  Serial.printf("TDS: %.2f ppm\n", tds);
  Serial.printf("pH: %.2f\n", ph);
  Serial.printf("HTTP status: %d\n", httpStatus);
  Serial.printf("Server response: %s\n", response.c_str());
}

void finishMeasurement() {
  std::sort(tdsSamples, tdsSamples + SAMPLE_COUNT);
  const uint16_t medianAdc =
      (tdsSamples[(SAMPLE_COUNT / 2) - 1] + tdsSamples[SAMPLE_COUNT / 2]) / 2;

  float voltage = 0.0f;
  const float tds = calculateTds(medianAdc, voltage);
  sendReading(voltage, tds, readPh());
}

void setup() {
  Serial.begin(115200);
  analogReadResolution(12);
  analogSetPinAttenuation(TDS_PIN, ADC_11db);
  if (USE_PH_SENSOR) {
    analogSetPinAttenuation(PH_PIN, ADC_11db);
  }

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  lastWifiReconnectAt = millis();
  Serial.println("Connecting to Wi-Fi...");
}

void loop() {
  maintainWiFi();
  const unsigned long now = millis();

  if (!sampling &&
      (!hasStartedMeasurement ||
       now - lastMeasurementStartedAt >= MEASUREMENT_INTERVAL_MS)) {
    sampling = true;
    hasStartedMeasurement = true;
    lastMeasurementStartedAt = now;
    sampleIndex = 0;
    tdsSamples[sampleIndex++] = analogRead(TDS_PIN);
    lastSampleAt = now;
  }

  if (sampling && now - lastSampleAt >= SAMPLE_INTERVAL_MS) {
    tdsSamples[sampleIndex++] = analogRead(TDS_PIN);
    lastSampleAt = now;

    if (sampleIndex >= SAMPLE_COUNT) {
      sampling = false;
      finishMeasurement();
    }
  }
}
