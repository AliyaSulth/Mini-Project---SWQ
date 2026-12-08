#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>

const char* WIFI_SSID = "REDMI Note 17 Pro 5G";
const char* WIFI_PASSWORD = "123456789";
const char* SERVER_URL = "http://192.168.1.113:5000/api/readings";

constexpr uint8_t PH_PIN = 34;
constexpr uint8_t TDS_PIN = 35;
constexpr uint8_t SAMPLE_COUNT = 10;
constexpr uint8_t TRIM_COUNT = 2;
constexpr unsigned long SEND_INTERVAL_MS = 2000;
constexpr unsigned long WIFI_RECONNECT_INTERVAL_MS = 10000;
constexpr float ADC_REFERENCE_VOLTAGE = 3.3f;
constexpr float ADC_MAX_COUNT = 4095.0f;
constexpr float NEUTRAL_VOLTAGE = 2.50f;
constexpr float PH_SLOPE = 0.18f;
constexpr float WATER_TEMPERATURE_C = 25.0f;

unsigned long lastCycleStartedAt = 0;
unsigned long lastWifiReconnectAt = 0;
bool firstCycle = true;
bool wifiConnectedPreviously = false;

float readFilteredVoltage(uint8_t pin) {
  uint16_t samples[SAMPLE_COUNT];
  for (uint8_t i = 0; i < SAMPLE_COUNT; ++i) {
    samples[i] = analogRead(pin);
    delay(10);
  }

  for (uint8_t i = 0; i < SAMPLE_COUNT - 1; ++i) {
    for (uint8_t j = i + 1; j < SAMPLE_COUNT; ++j) {
      if (samples[i] > samples[j]) {
        const uint16_t value = samples[i];
        samples[i] = samples[j];
        samples[j] = value;
      }
    }
  }

  uint32_t trimmedSum = 0;
  for (uint8_t i = TRIM_COUNT; i < SAMPLE_COUNT - TRIM_COUNT; ++i) {
    trimmedSum += samples[i];
  }

  const float averageAdc =
      trimmedSum / static_cast<float>(SAMPLE_COUNT - 2 * TRIM_COUNT);
  return averageAdc * (ADC_REFERENCE_VOLTAGE / ADC_MAX_COUNT);
}

float calculatePh(float voltage) {
  const float ph = 7.0f + ((NEUTRAL_VOLTAGE - voltage) / PH_SLOPE);
  return constrain(ph, 0.0f, 14.0f);
}

float calculateTds(float voltage) {
  const float temperatureCoefficient =
      1.0f + 0.02f * (WATER_TEMPERATURE_C - 25.0f);
  const float compensatedVoltage = voltage / temperatureCoefficient;
  const float voltageSquared = compensatedVoltage * compensatedVoltage;
  const float voltageCubed = voltageSquared * compensatedVoltage;
  const float tds = (133.42f * voltageCubed -
                     255.86f * voltageSquared +
                     857.39f * compensatedVoltage) * 0.5f;
  return tds < 0.0f ? 0.0f : tds;
}

void maintainWiFi() {
  if (WiFi.status() == WL_CONNECTED) {
    if (!wifiConnectedPreviously) {
      wifiConnectedPreviously = true;
      Serial.printf("Wi-Fi connected. ESP32 IP: %s\n",
                    WiFi.localIP().toString().c_str());
    }
    return;
  }

  if (wifiConnectedPreviously) {
    wifiConnectedPreviously = false;
    Serial.println("Wi-Fi connection lost.");
  }

  const unsigned long now = millis();
  if (now - lastWifiReconnectAt >= WIFI_RECONNECT_INTERVAL_MS) {
    lastWifiReconnectAt = now;
    Serial.println("Wi-Fi disconnected; attempting reconnect.");
    WiFi.reconnect();
  }
}

void sendReading(float phVoltage, float ph, float tdsVoltage, float tds) {
  const String payload = "{\"tds\":" + String(tds, 2) +
                         ",\"ph\":" + String(ph, 2) + "}";
  Serial.printf("pH: %.2f (GPIO %u, %.3f V) | TDS: %.2f ppm (GPIO %u, %.3f V)\n",
                ph, static_cast<unsigned>(PH_PIN), phVoltage, tds,
                static_cast<unsigned>(TDS_PIN), tdsVoltage);
  Serial.printf("POST %s -> %s\n", SERVER_URL, payload.c_str());

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("POST skipped: Wi-Fi is not connected.");
    return;
  }

  WiFiClient client;
  HTTPClient http;
  http.setTimeout(3000);
  if (!http.begin(client, SERVER_URL)) {
    Serial.println("POST failed: could not start HTTP connection.");
    return;
  }

  http.addHeader("Content-Type", "application/json");
  const int status = http.POST(payload);
  Serial.printf("HTTP status: %d\n", status);
  if (status > 0) {
    Serial.printf("Server response: %s\n", http.getString().c_str());
  } else {
    Serial.printf("POST error: %s\n", http.errorToString(status).c_str());
  }
  http.end();
}

void setup() {
  Serial.begin(115200);
  analogReadResolution(12);
  analogSetPinAttenuation(PH_PIN, ADC_11db);
  analogSetPinAttenuation(TDS_PIN, ADC_11db);

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  lastWifiReconnectAt = millis();
  Serial.println("Starting water quality monitor; connecting to Wi-Fi.");
}

void loop() {
  maintainWiFi();
  const unsigned long now = millis();
  if (!firstCycle && now - lastCycleStartedAt < SEND_INTERVAL_MS) {
    delay(10);
    return;
  }

  firstCycle = false;
  lastCycleStartedAt = millis();

  const float phVoltage = readFilteredVoltage(PH_PIN);
  const float ph = calculatePh(phVoltage);
  const float tdsVoltage = readFilteredVoltage(TDS_PIN);
  const float tds = calculateTds(tdsVoltage);
  sendReading(phVoltage, ph, tdsVoltage, tds);
}
