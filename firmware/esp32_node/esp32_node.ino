/*
  BODEGA IoT - Firmware para ESP32
  Versión: v1.1.0 — Agregado sensor Hall interno
  Conexiones:
    - GPIO4  → DS18B20 (temperatura externa)
    - I2C    → BH1750 (luz de precisión)
    - GPIO2  → LED indicador
  - Sensor Hall interno (hall_sens_read)
  Funcionalidades:
    - WiFi Station
    - Servidor OTA (puerto 3232)
    - HTTP endpoint de telemetría + Hall dedicado
    - Lectura real del sensor Hall interno del ESP32
    - Heartbeat periódico con valor del Hall
    - Recepción de comandos por serial
*/

#include <WiFi.h>
#include <ArduinoOTA.h>
#include <WebServer.h>

// Declaración del sensor Hall interno (está en librtc.a pero no en headers)
extern "C" {
  int hall_sens_read(void);
}

// ============================================================
// CONFIGURACIÓN
// ============================================================
const char* WIFI_SSID = "RED LEONIDAS";
const char* WIFI_PASS = "Janier13";
const char* DEVICE_ID = "esp32_node";
const char* FW_VERSION = "v1.2.0";

// Servidor HTTP interno para status
WebServer server(80);

// Pin LED
#define PIN_LED 2

// Variables de telemetría
float sim_temp = 24.5;
float sim_hum = 55.0;
float sim_light = 300.0;
bool sim_motion = false;
int hall_raw = 0;           // valor crudo del sensor Hall (0-4095)
float hall_mili = 0.0;      // aproximación en mV

unsigned long telemetry_interval = 15000; // 15s
unsigned long last_telemetry = 0;
unsigned long last_heartbeat = 0;
unsigned long uptime_seconds = 0;

// ============================================================
// LECTURA SENSOR HALL INTERNO
// ============================================================
void readHallSensor() {
  // hall_sens_read() es nativa del SDK ESP32
  // Lee el sensor Hall interno (~0-4095, 12-bit ADC)
  hall_raw = hall_sens_read();
  // Conversión aproximada: 0-4095 → 0-3300mV (con Vref 3.3V)
  hall_mili = (hall_raw / 4095.0) * 3300.0;
}

// ============================================================
// OTA SETUP
// ============================================================
void setupOTA() {
  ArduinoOTA.setHostname("esp32-bodega");
  ArduinoOTA.setPassword("ota_bodega_2025");

  ArduinoOTA.onStart([]() {
    Serial.println("\n🔄 OTA: Iniciando actualización...");
  });
  ArduinoOTA.onEnd([]() {
    Serial.println("\n✅ OTA: Actualización completa. Reiniciando...");
  });
  ArduinoOTA.onProgress([](unsigned int progress, unsigned int total) {
    Serial.printf("OTA: %u%%\r", (progress * 100) / total);
  });
  ArduinoOTA.onError([](ota_error_t error) {
    Serial.printf("OTA: Error %d\n", error);
  });
  ArduinoOTA.begin();
  Serial.println("OTA listo en puerto 3232");
}

// ============================================================
// SERVIDOR HTTP
// ============================================================
void setupHTTPServer() {
  // Endpoint: GET /status
  server.on("/status", HTTP_GET, []() {
    readHallSensor();
    String json = "{";
    json += "\"device\":\"" + String(DEVICE_ID) + "\",";
    json += "\"firmware\":\"" + String(FW_VERSION) + "\",";
    json += "\"uptime_s\":" + String(millis() / 1000) + ",";
    json += "\"wifi_rssi\":" + String(WiFi.RSSI()) + ",";
    json += "\"temperature\":" + String(sim_temp) + ",";
    json += "\"humidity\":" + String(sim_hum) + ",";
    json += "\"light_lux\":" + String(sim_light) + ",";
    json += "\"hall_raw\":" + String(hall_raw) + ",";
    json += "\"hall_mv\":" + String(hall_mili) + ",";
    json += "\"heap_free\":" + String(ESP.getFreeHeap());
    json += "}";
    server.send(200, "application/json", json);
  });

  // Endpoint: GET /telemetry
  server.on("/telemetry", HTTP_GET, []() {
    readHallSensor();
    String json = "{";
    json += "\"device_id\":\"" + String(DEVICE_ID) + "\",";
    json += "\"firmware\":\"" + String(FW_VERSION) + "\",";
    json += "\"temperature\":" + String(sim_temp) + ",";
    json += "\"humidity\":" + String(sim_hum) + ",";
    json += "\"light_level\":" + String(sim_light) + ",";
    json += "\"motion_detected\":";
    json += sim_motion ? "true" : "false";
    json += ",";
    json += "\"hall_raw\":" + String(hall_raw) + ",";
    json += "\"hall_mv\":" + String(hall_mili) + ",";
    json += "\"wifi_rssi\":" + String(WiFi.RSSI()) + ",";
    json += "\"uptime_ms\":" + String(millis());
    json += "}";
    server.send(200, "application/json", json);
  });

  // Endpoint: GET /hall — lectura exclusiva del sensor Hall
  server.on("/hall", HTTP_GET, []() {
    readHallSensor();
    String json = "{";
    json += "\"device\":\"" + String(DEVICE_ID) + "\",";
    json += "\"hall_raw\":" + String(hall_raw) + ",";
    json += "\"hall_mv\":" + String(hall_mili) + ",";
    json += "\"status\":\"ok\"";
    json += "}";
    server.send(200, "application/json", json);
  });

  // Endpoint: POST /command
  server.on("/command", HTTP_POST, []() {
    if (server.hasArg("cmd")) {
      String cmd = server.arg("cmd");
      processCommand(cmd);
      server.send(200, "text/plain", "OK: " + cmd);
    } else {
      server.send(400, "text/plain", "Missing cmd");
    }
  });

  // Endpoint: GET /reset
  server.on("/reset", HTTP_GET, []() {
    server.send(200, "text/plain", "Reiniciando en 3s...");
    delay(3000);
    ESP.restart();
  });

  server.begin();
  Serial.println("Servidor HTTP iniciado en puerto 80");
}

// ============================================================
// SIMULACIÓN DE SENSORES
// ============================================================
void simulateSensors() {
  sim_temp += random(-10, 10) / 10.0;
  sim_hum += random(-20, 20) / 10.0;
  sim_light += random(-50, 50);
  sim_motion = random(0, 10) > 8;

  // Mantener rangos dentro de lo realista
  sim_temp = constrain(sim_temp, 18.0, 35.0);
  sim_hum = constrain(sim_hum, 30.0, 80.0);
  sim_light = constrain(sim_light, 0.0, 1000.0);
}

// ============================================================
// COMANDOS
// ============================================================
void processCommand(const String& cmd) {
  if (cmd == "REBOOT") {
    Serial.println("Comando: REINICIAR");
    delay(1000);
    ESP.restart();
  } else if (cmd == "HEARTBEAT") {
    Serial.println("Comando: HEARTBEAT - OK");
  } else if (cmd.startsWith("INTERVAL:")) {
    int interval = cmd.substring(9).toInt();
    if (interval > 0) {
      telemetry_interval = interval * 1000;
      Serial.printf("Intervalo telemetría = %ds\n", interval);
    }
  } else if (cmd == "ENERGY_SAVE") {
    telemetry_interval = 60000;
    Serial.println("Modo ahorro energético activado");
  } else if (cmd == "SIM_HIGH_TEMP") {
    sim_temp = 42.0;
    Serial.println("Simulación: temperatura alta forzada");
  } else if (cmd == "SIM_NORMAL") {
    sim_temp = 24.0;
    sim_hum = 55.0;
    sim_light = 300.0;
    Serial.println("Simulación: valores normalizados");
  } else if (cmd == "HALL") {
    readHallSensor();
    Serial.printf("Hall: raw=%d (%.1f mV)\n", hall_raw, hall_mili);
  } else if (cmd == "HALL_RAW") {
    readHallSensor();
    Serial.println(hall_raw);
  } else {
    Serial.printf("Comando desconocido: %s\n", cmd.c_str());
  }
}

// ============================================================
// SETUP
// ============================================================
void setup() {
  Serial.begin(115200);
  delay(1000);

  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, LOW);

  Serial.println("\n========================================");
  Serial.println("  BODEGA IoT - ESP32 NODE");
  Serial.println("  Firmware v1.2.0 — Sensor Hall + WiFi RED LEONIDAS");
  Serial.println("========================================");

  // WiFi
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("Conectando WiFi");
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 40) {
    delay(500);
    Serial.print(".");
    attempts++;
    digitalWrite(PIN_LED, !digitalRead(PIN_LED));
  }
  digitalWrite(PIN_LED, HIGH);

  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\n✅ WiFi conectado");
    Serial.printf("   IP:  %s\n", WiFi.localIP().toString().c_str());
    Serial.printf("   MAC: %s\n", WiFi.macAddress().c_str());
    Serial.printf("   RSSI: %d dBm\n", WiFi.RSSI());
  } else {
    Serial.println("\n⚠️ WiFi NO conectado (modo simulación local)");
  }

  setupOTA();
  setupHTTPServer();

  // Lectura inicial del sensor Hall
  readHallSensor();
  Serial.printf("📊 Sensor Hall: raw=%d (%.1f mV)\n", hall_raw, hall_mili);

  Serial.println("\n✅ Sistema listo");
  Serial.printf("   Comandos: REBOOT, HEARTBEAT, INTERVAL:<s>, ENERGY_SAVE\n");
  Serial.printf("            SIM_HIGH_TEMP, SIM_NORMAL, HALL, HALL_RAW\n");
  Serial.println("========================================\n");
}

// ============================================================
// LOOP PRINCIPAL
// ============================================================
void loop() {
  ArduinoOTA.handle();
  server.handleClient();
  simulateSensors();

  // Heartbeat cada 30s con valor del Hall
  unsigned long now = millis();
  if (now - last_heartbeat > 30000) {
    last_heartbeat = now;
    uptime_seconds = now / 1000;
    readHallSensor();
    Serial.printf("[HB] %s | Hall:%d (%dmV) T:%.1f°C H:%.0f%% L:%.0flux WiFi:%ddBm Uptime:%lus\n",
                  FW_VERSION,
                  hall_raw, (int)hall_mili,
                  sim_temp, sim_hum, sim_light, WiFi.RSSI(), uptime_seconds);
  }

  // LED: heartbeat visual
  static unsigned long last_blink = 0;
  if (now - last_blink > 2000) {
    last_blink = now;
    digitalWrite(PIN_LED, !digitalRead(PIN_LED));
  }

  // Comandos por serial
  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd.length() > 0) {
      processCommand(cmd);
    }
  }

  delay(10);
}
