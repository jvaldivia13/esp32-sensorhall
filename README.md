# ESP32 Sensor Hall — Dashboard + Alertas

Monitor en tiempo real del sensor Hall interno del ESP32, con dashboard web responsivo y alertas vía Telegram.

## 📦 Estructura

```
esp32-sensorhall/
├── firmware/esp32_node/
│   └── esp32_node.ino        # Firmware v1.2.0 para ESP32
└── dashboard/
    ├── server.py              # Servidor HTTP + SSE (ThreadingHTTPServer)
    ├── index.html             # Dashboard web (glassmorphism, responsive)
    └── alerter.py             # Monitor de alertas Telegram automáticas
```

## 🧠 Firmware (ESP32)

- **Sensor Hall interno** — lectura vía `hall_sens_read()` (baseline ~65490 raw)
- **Endpoints HTTP:** `/hall` (raw + mV), `/status` (firmware, uptime, WiFi RSSI), `/telemetry`
- **WiFi** — conexión automática con persistencia en NVS
- **Compilado con:** Arduino core 3.3.8, FQBN `esp32:esp32:esp32`

### Requisitos
- ESP32 (DOIT ESP32 DEVKIT V1 o similar)
- Arduino CLI o PlatformIO

### Compilar y flashear
```bash
arduino-cli compile --fqbn esp32:esp32:esp32 firmware/esp32_node/
arduino-cli upload -p /dev/ttyUSB0 --fqbn esp32:esp32:esp32 firmware/esp32_node/
```

## 📊 Dashboard

- **3 gráficos en vivo:** Raw, voltaje (mV), histograma de desviación
- **Cards de estado:** Raw, mV, desviación, campo magnético
- **Gauge animado:** Intensidad del campo con gradiente dinámico
- **Registro de eventos:** Detección de imán, normalización, errores
- **Selector de tema:** Fondo ajustable (5 presets + color personalizado)
- **Responsive:** Adaptable a móvil y escritorio
- **Datos en tiempo real:** SSE (Server-Sent Events) cada 500 ms + polling de respaldo

### Iniciar servidor
```bash
cd dashboard
python3 server.py
# Dashboard en http://localhost:8083
```

### Túnel público (Serveo)
```bash
ssh -R 80:localhost:8083 serveo.net
```

## 🚨 Alertas Telegram

El `alerter.py` monitorea el sensor Hall y envía alertas automáticas cuando detecta un campo magnético (desviación > ±20 del baseline).

- **Cooldown:** 10 segundos entre alertas
- **Notificaciones:** "🧲 ¡Imán detectado!" + "✅ Normalizado"
- **Independiente:** Corre como proceso separado del servidor

### Iniciar alerter
```bash
cd dashboard
echo "cd /home/pi/hall_dashboard && python3 alerter.py" | at now
```

## 🔧 Especificaciones técnicas

| Parámetro | Valor |
|-----------|-------|
| Baseline Hall | ~65490 raw |
| Umbral de alerta | ±20 δ |
| Umbral fuerte | ±150 δ |
| Frecuencia lectura | 500 ms (SSE) |
| Puerto servidor | 8083 |
| Conexión ESP32 | WiFi → HTTP |

## 🛠️ Stack
- **ESP32** — Arduino core 3.3.8, WiFi, HTTP server
- **Python 3** — HTTP server + SSE, alerter Telegram
- **HTML/CSS/JS** — Dashboard con Chart.js, glassmorphism
- **Telegram Bot API** — Alertas automáticas
- **Serveo** — Túnel público gratuito
