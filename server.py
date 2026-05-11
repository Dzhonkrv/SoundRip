"""
server.py — Backend Flask para el descargador de audio de YouTube
=================================================================

INSTALACIÓN:
    pip install flask yt-dlp flask-cors

EJECUCIÓN:
    python server.py

Abre tu navegador en: http://localhost:5000
"""

import os
import re
import threading
import uuid
from pathlib import Path

import yt_dlp
from flask import Flask, jsonify, request, send_file, after_this_request
from flask_cors import CORS

# ── Configuración ─────────────────────────────────────────────────────────────

app = Flask(__name__, static_folder=".", static_url_path="")
CORS(app)  # permite peticiones desde el frontend

DOWNLOAD_DIR = Path("downloads")
DOWNLOAD_DIR.mkdir(exist_ok=True)

# Almacena el progreso de cada descarga en memoria {job_id: {...}}
jobs: dict[str, dict] = {}


# ── Utilidades ─────────────────────────────────────────────────────────────────

def es_url_valida(url: str) -> bool:
    patron = re.compile(
        r"^(https?://)?(www\.)?"
        r"(youtube\.com/watch\?.*v=[\w-]+"
        r"|youtu\.be/[\w-]+"
        r"|youtube\.com/shorts/[\w-]+"
        r"|youtube\.com/playlist\?.*list=[\w-]+)"
    )
    return bool(patron.match(url.strip()))


def construir_opciones(job_id: str, output_template: str) -> dict:
    """Opciones de yt-dlp con hook que actualiza el estado del job."""

    def hook(d: dict):
        if d["status"] == "downloading":
            pct_str = d.get("_percent_str", "0%").strip().replace("%", "")
            try:
                pct = float(pct_str)
            except ValueError:
                pct = 0
            jobs[job_id].update({
                "status": "downloading",
                "percent": pct,
                "speed": d.get("_speed_str", "").strip(),
                "eta": d.get("_eta_str", "").strip(),
                "filename": d.get("filename", ""),
            })
        elif d["status"] == "finished":
            jobs[job_id].update({
                "status": "converting",
                "percent": 99,
                "filename": d.get("filename", ""),
            })

    return {
        "format": "bestaudio/best",
        "outtmpl": output_template,
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "0",
        }],
        "quiet": True,
        "no_warnings": True,
        "extractor_args": {"youtube": {"player_client": ["ios", "web", "android"]}},
        "add_metadata": True,
        "postprocessor_args": ["-id3v2_version", "3"],
        "progress_hooks": [hook],
        "ignoreerrors": True,
    }


# ── Rutas ──────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    """Sirve el frontend."""
    return send_file("index.html")


@app.route("/api/info", methods=["POST"])
def get_info():
    """Devuelve metadatos del video/playlist antes de descargar."""
    data = request.get_json()
    url = (data or {}).get("url", "").strip()

    if not url or not es_url_valida(url):
        return jsonify({"error": "URL de YouTube no válida"}), 400

    try:
        opts = {
            "quiet": True,
            "no_warnings": True,
            "extract_flat": True,  # no descarga, solo metadatos
            "extractor_args": {"youtube": {"player_client": ["ios", "web", "android"]}},
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)

        es_playlist = info.get("_type") == "playlist" or "entries" in info

        if es_playlist:
            entradas = info.get("entries") or []
            disponibles = [e for e in entradas if e]
            return jsonify({
                "type": "playlist",
                "title": info.get("title", "Playlist"),
                "channel": info.get("uploader") or info.get("channel", ""),
                "count": len(disponibles),
                "thumbnail": (disponibles[0].get("thumbnail") if disponibles else None),
            })
        else:
            return jsonify({
                "type": "video",
                "title": info.get("title", ""),
                "channel": info.get("uploader", ""),
                "duration": info.get("duration_string", ""),
                "thumbnail": info.get("thumbnail", ""),
            })

    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/download", methods=["POST"])
def start_download():
    """Inicia la descarga en un hilo separado y devuelve el job_id."""
    data = request.get_json()
    url = (data or {}).get("url", "").strip()

    if not url or not es_url_valida(url):
        return jsonify({"error": "URL no válida"}), 400

    job_id = str(uuid.uuid4())
    jobs[job_id] = {"status": "starting", "percent": 0}

    def run():
        try:
            es_playlist = "list=" in url
            if es_playlist:
                template = str(DOWNLOAD_DIR / "%(playlist_title)s" / "%(playlist_index)02d - %(title)s.%(ext)s")
            else:
                template = str(DOWNLOAD_DIR / "%(title)s.%(ext)s")

            opts = construir_opciones(job_id, template)
            if es_playlist:
                opts["yes_playlist"] = True

            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)

            # Determina el path final del MP3
            if es_playlist:
                carpeta = info.get("title", "playlist")
                jobs[job_id].update({
                    "status": "done",
                    "percent": 100,
                    "result_type": "playlist",
                    "folder": carpeta,
                })
            else:
                titulo = info.get("title", "audio")
                mp3_path = str(DOWNLOAD_DIR / f"{titulo}.mp3")
                jobs[job_id].update({
                    "status": "done",
                    "percent": 100,
                    "result_type": "file",
                    "filename": f"{titulo}.mp3",
                    "filepath": mp3_path,
                })

        except Exception as exc:
            jobs[job_id].update({"status": "error", "error": str(exc)})

    threading.Thread(target=run, daemon=True).start()
    return jsonify({"job_id": job_id})


@app.route("/api/progress/<job_id>")
def get_progress(job_id: str):
    """Devuelve el estado actual de un job de descarga."""
    job = jobs.get(job_id)
    if not job:
        return jsonify({"error": "Job no encontrado"}), 404
    return jsonify(job)


@app.route("/api/file/<job_id>")
def download_file(job_id: str):
    """Envía el archivo MP3 al navegador para descarga."""
    job = jobs.get(job_id)
    if not job or job.get("status") != "done":
        return jsonify({"error": "Archivo no listo"}), 404

    filepath = job.get("filepath")
    filename = job.get("filename", "audio.mp3")

    if not filepath or not os.path.exists(filepath):
        return jsonify({"error": "Archivo no encontrado en el servidor"}), 404

    @after_this_request
    def cleanup(response):
        # Borra el archivo del servidor después de enviarlo
        try:
            os.remove(filepath)
            del jobs[job_id]
        except Exception:
            pass
        return response

    return send_file(
        filepath,
        as_attachment=True,
        download_name=filename,
        mimetype="audio/mpeg",
    )


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 50)
    print("  🎵  YT Audio Downloader — Servidor Web")
    print("  Abre: http://localhost:5000")
    print("=" * 50)
    app.run(debug=False, port=5000, threaded=True)
