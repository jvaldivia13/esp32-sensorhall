#!/usr/bin/env python3
"""
Hall Sensor Dashboard Server v2.0
Lee el sensor Hall del ESP32 vía HTTP (WiFi) y lo sirve vía SSE + HTTP.
"""

import json
import time
import threading
import os
import signal
import sys
import urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

PORT = 8083
ESP32_IP = "192.168.18.56"  # IP del ESP32 en RED LEONIDAS
ESP32_HALL_URL = f"http://{ESP32_IP}/hall"
HTML_FILE = os.path.join(os.path.dirname(__file__), "index.html")

# Última lectura del Hall
hall_data = {
    "raw": 0,
    "mv": 0.0,
    "timestamp": 0,
    "error": None,
}

sse_clients = []
running = True


def read_hall_http():
    """Lee el sensor Hall del ESP32 vía HTTP (endpoint /hall)."""
    try:
        req = urllib.request.Request(ESP32_HALL_URL)
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode())
            hall_data["raw"] = int(data.get("hall_raw", 0))
            hall_data["mv"] = float(data.get("hall_mv", 0.0))
            hall_data["timestamp"] = int(time.time() * 1000)
            hall_data["error"] = None
    except Exception as e:
        hall_data["error"] = str(e)
        hall_data["timestamp"] = int(time.time() * 1000)


def http_reader_loop():
    global running
    while running:
        read_hall_http()
        time.sleep(0.5)


class HallHTTPHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        print(f"[HTTP] {args[0]} {args[1]} {args[2]}")

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            try:
                with open(HTML_FILE, "rb") as f:
                    self.wfile.write(f.read())
            except FileNotFoundError:
                self.wfile.write(b"<h1>Dashboard no encontrado</h1>")
        elif path == "/data":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps(hall_data).encode())
        elif path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Connection", "keep-alive")
            self.end_headers()

            client_id = id(self)
            sse_clients.append(self)

            try:
                while running:
                    try:
                        data = json.dumps(hall_data)
                        self.wfile.write(f"data: {data}\n\n".encode())
                        self.wfile.flush()
                        time.sleep(0.5)
                    except (BrokenPipeError, ConnectionResetError):
                        break
            finally:
                if self in sse_clients:
                    sse_clients.remove(self)
        elif path == "/api/hall":
            # Forzar lectura inmediata
            read_hall_http()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps(hall_data).encode())
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"404 Not Found")

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()


def cleanup(signum=None, frame=None):
    global running
    print("\n[Server] Cerrando...")
    running = False
    # Notificar a clientes SSE
    for client in sse_clients[:]:
        try:
            client.wfile.write(b"event: shutdown\ndata: {}\n\n")
        except:
            pass
    sys.exit(0)


if __name__ == "__main__":
    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    print(f"[Server] Iniciando en puerto {PORT}...")
    print(f"[Server] Leyendo Hall desde ESP32 WiFi ({ESP32_IP})")

    # Iniciar hilo de lectura HTTP
    reader_thread = threading.Thread(target=http_reader_loop, daemon=True)
    reader_thread.start()

    # Servidor HTTP
    server = ThreadingHTTPServer(("0.0.0.0", PORT), HallHTTPHandler)
    print(f"[Server] Dashboard: http://localhost:{PORT}")
    print(f"[Server] SSE:       http://localhost:{PORT}/events")
    print(f"[Server] JSON:      http://localhost:{PORT}/data")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        cleanup()
