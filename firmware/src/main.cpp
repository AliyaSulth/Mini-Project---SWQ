#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>

// ================= Wi-Fi & Backend Configuration =================
const char* WIFI_SSID     = "REDMI Note 17 Pro 5G"; // Replace with your hotspot SSID
const char* WIFI_PASSWORD = "123456789"; // Replace with your hotspot password
const char* SERVER_URL    = "http://192.168.1.113:5000/api/readings"; // Replace with Jayanth's IPv4

// ================= Pin & Sensor Configuration ====================
#define TDS_PIN 34
#define PH_PIN  35

const bool USE_PH_SENSOR = false; // Set to true next week when pH sensor arrives
const float VREF = 3.3;           // ESP32 ADC reference voltage
const int SCOUNT = 30;            // Number of samples for median filter
const float TEMPERATURE = 25.0;   // Default water temperature in Celsius

// pH calibration constants (used next week when USE_PH_SENSOR = true)
const float PH_VOLTAGE_AT_PH7 = 1.65;
const float PH_VOLTAGE_AT_PH4 = 2.05;

int analogBuffer[SCOUNT];
int analogBufferTemp[SCOUNT];
unsigned long lastSendTime = 0;
const unsigned long SEND_INTERVAL = 5000; // Send every 5 seconds

// Median filter to remove analog noise
int getMedianNum(int bArray[], int iFilterLen) {
  int bTab[iFilterLen];
  for (byte i = 0; i < iFilterLen; i++) {
    bTab[i] = bArray[i];
  }
  int i, j, bTemp;
  for (j = 0; j < iFilterLen - 1; j++) {
    for (i = 0; i < iFilterLen - j - 1; i++) {
      if (bTab[i] > bTab[i + 1]) {
        bTemp = bTab[i];
        bTab[i] = bTab[i + 1];
        bTab[i + 1] = bTemp;
      }
    }
  }
  if ((iFilterLen & 1) > 0) {
    bTemp = bTab[(iFilterLen - 1) / 2];
  } else {
    bTemp = (bTab[iFilterLen / 2] + bTab[iFilterLen / 2 - 1]) / 2;
  }
  return bTemp;
}

float readTDS() {
  for (int i = 0; i < SCOUNT; i++) {
    analogBuffer[i] = analogRead(TDS_PIN);
    delay(20);
  }
  int medianADC = getMedianNum(analogBuffer, SCOUNT);
  float averageVoltage = medianADC * (VREF / 4095.0);

  // Temperature compensation formula
  float compensationCoefficient = 1.0 + 0.02 * (TEMPERATURE - 25.0);
  float compensationVoltage = averageVoltage / compensationCoefficient;

  // Convert voltage to TDS (ppm)
  float tdsValue = (133.42 * pow(compensationVoltage, 3)
                  - 255.86 * pow(compensationVoltage, 2)
                  + 857.39 * compensationVoltage) * 0.5;

  return (tdsValue < 0) ? 0.0 : tdsValue;
}

float readPH() {
  if (!USE_PH_SENSOR) {
    return 7.2; // Simulated normal pH until pH sensor arrives next week
  }
  int rawPH = analogRead(PH_PIN);
  float voltage = rawPH * (VREF / 4095.0);
  float slope = (4.0 - 7.0) / (PH_VOLTAGE_AT_PH4 - PH_VOLTAGE_AT_PH7);
  float phValue = 7.0 + slope * (voltage - PH_VOLTAGE_AT_PH7);
  return constrain(phValue, 0.0, 14.0);
}

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;

  Serial.print("Connecting to WiFi");
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 20) {
    delay(500);
    Serial.print(".");
    attempts++;
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\nWiFi Connected! ESP32 IP: " + WiFi.localIP().toString());
  } else {
    Serial.println("\nWiFi connection failed. Will retry...");
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(TDS_PIN, INPUT);
  pinMode(PH_PIN, INPUT);
  connectWiFi();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
  }

  if (millis() - lastSendTime >= SEND_INTERVAL) {
    lastSendTime = millis();

    float tds = readTDS();
    float ph  = readPH();

    String jsonPayload = "{\"tds\": " + String(tds, 2) + ", \"ph\": " + String(ph, 2) + "}";
    Serial.println("Sending -> " + jsonPayload);

    if (WiFi.status() == WL_CONNECTED) {
      HTTPClient http;
      http.begin(SERVER_URL);
      http.addHeader("Content-Type", "application/json");

      int httpResponseCode = http.POST(jsonPayload);
      Serial.print("HTTP Status: ");
      Serial.println(httpResponseCode);

      if (httpResponseCode > 0) {
        Serial.println("Response: " + http.getString());
      }
      http.end();
    }
  }
}