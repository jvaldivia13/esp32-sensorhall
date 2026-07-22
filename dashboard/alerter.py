#!/usr/bin/env python3
"""
Hall Sensor Alerter v2.0
Monitorea el sensor Hall del ESP32 vía HTTP (WiFi) y envía alertas por Telegram
cuando detecta variaciones magnéticas (anomalías).
"""

import json
import time
import requests
import os
import sys
import signal
import urllib.request

# ============================================================
# CONFIGURACIÓN
# ============================================================
ESP32_IP = "192.168.18.56"          # IP del ESP32 en RED LEONIDAS
ESP32_HALL_URL = f"http://{ESP32_IP}/hall"
BASELINE = 65490        # Baseline sin campo magnético
THRESHOLD = 20          # Mínima desviación para considerar anomalía
COOLDOWN = 10           # Segundos entre alertas del mismo tipo
POLL_INTERVAL = 0.5     # Segundos entre lecturas (500ms)
TELEGRAM_BOT_TOKEN = "8773556616:AAFmyHx_5fmRKf34r5FeCH1F9XdGZ_5v6TI"
TELEGRAM_CHAT_ID = "7754728669"
ALERT_LOG = "/tmp/hall_alertas.log"

# ============================================================
# ESTADO
# ============================================================
last_alert_time = 0
last_state = "quiet"    # quiet | anomaly
running = True
alert_count = 0


def log(msg):
    """Escribe en log y stdout."""
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    try:
        with open(ALERT_LOG, "a") as f:
            f.write(line + "\n")
    except:
        pass


def send_telegram(message):
    """Envía un mensaje por Telegram."""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
    }
    try:
        r = requests.post(url, json=payload, timeout=10)
        if r.status_code == 200:
            log(f"[Telegram] ✅ Mensaje enviado")
        else:
            log(f"[Telegram] ⚠️ Error {r.status_code}: {r.text[:200]}")
    except Exception as e:
        log(f"[Telegram] ❌ Error de conexión: {e}")


def read_hall_http():
    """Lee el valor Hall del ESP32 vía HTTP (endpoint /hall)."""
    try:
        req = urllib.request.Request(ESP32_HALL_URL)
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode())
            raw_val = int(data.get("hall_raw", 0))
            return raw_val
    except Exception as e:
        log(f"[HTTP] ⚠️ Error leyendo Hall: {e}")
        return None


def check_and_alert(raw_value):
    """Evalúa si hay anomalía y envía alerta si aplica."""
    global last_alert_time, last_state, alert_count

    if raw_value is None:
        return

    deviation = raw_value - BASELINE
    abs_dev = abs(deviation)
    now = time.time()

    if abs_dev > THRESHOLD:
        # ANOMALÍA DETECTADA
        direction = "acercando" if deviation > 0 else "alejando/reversa"
        strength = "débil" if abs_dev < 50 else "moderado" if abs_dev < 150 else "fuerte"
        delta_str = f"{'+' if deviation > 0 else ''}{deviation}"

        if last_state != "anomaly" or (now - last_alert_time) > COOLDOWN:
            alert_count += 1
            last_alert_time = now
            last_state = "anomaly"

            msg = (
                f"🧲 <b>ALERTA HALL — Campo Magnético</b>\n"
                f"─────────────────────\n"
                f"📊 <b>Valor:</b> {raw_value} raw ({((raw_value/4095)*3300):.1f} mV)\n"
                f"📉 <b>Desviación:</b> {delta_str} δ\n"
                f"🧭 <b>Dirección:</b> {direction}\n"
                f"💪 <b>Intensidad:</b> {strength}\n"
                f"🕐 <b>Hora:</b> {time.strftime('%H:%M:%S')}\n"
                f"📋 <b>Alerta #{alert_count}</b>"
            )
            send_telegram(msg)
    else:
        # VOLVIÓ A LA NORMALIDAD
        if last_state == "anomaly":
            last_state = "quiet"
            duration = time.time() - last_alert_time
            msg = (
                f"✅ <b>Hall — Normalizado</b>\n"
                f"─────────────────────\n"
                f"📊 <b>Valor:</b> {raw_value} raw ({((raw_value/4095)*3300):.1f} mV)\n"
                f"💤 <b>Estado:</b> Sin campo magnético\n"
                f"⏱️ <b>Duración anomalía:</b> {duration:.0f}s\n"
                f"🕐 <b>Hora:</b> {time.strftime('%H:%M:%S')}"
            )
            send_telegram(msg)


def cleanup(signum=None, frame=None):
    global running
    log("[Alerter] Apagando...")
    running = False
    sys.exit(0)


def main():
    global running
    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    log("=" * 50)
    log("🧲 HALL ALERTER v2.0 — Iniciando...")
    log(f"🌐 ESP32 WiFi: {ESP32_IP}:80")
    log(f"📊 Baseline: {BASELINE} | Umbral: ±{THRESHOLD}")
    log(f"🤖 Bot Telegram: @Karim74Bot")
    log(f"👤 Chat ID: {TELEGRAM_CHAT_ID}")
    log(f"⏱️ Cooldown: {COOLDOWN}s")
    log("=" * 50)

    # Enviar alerta de inicio
    msg = (
        f"🟢 <b>Monitor Hall v2.0 — Inalámbrico</b>\n"
        f"─────────────────────\n"
        f"🌐 IP ESP32: {ESP32_IP}\n"
        f"📊 Baseline: {BASELINE}\n"
        f"⚠️ Umbral: ±{THRESHOLD} δ\n"
        f"⏱️ Cooldown: {COOLDOWN}s\n"
        f"🕐 {time.strftime('%H:%M:%S')}\n\n"
        f"Acerca un imán al ESP32 y recibirás una alerta 🧲"
    )
    send_telegram(msg)

    # Bucle principal
    log("[Alerter] Monitoreando (vía HTTP)...")
    consecutive_errors = 0
    while running:
        try:
            raw_val = read_hall_http()

            if raw_val is not None:
                consecutive_errors = 0
                check_and_alert(raw_val)
            else:
                consecutive_errors += 1
                if consecutive_errors > 10:
                    log("[Alerter] ⚠️ 10 errores consecutivos, no hay datos del ESP32")
                    consecutive_errors = 0

            time.sleep(POLL_INTERVAL)

        except Exception as e:
            log(f"[Alerter] ❌ Error inesperado: {e}")
            time.sleep(5)

    cleanup()


if __name__ == "__main__":
    main()
