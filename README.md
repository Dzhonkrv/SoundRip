# 🎵 SoundRip — YouTube to MP3 (Web App)

Descargador de audio de YouTube con interfaz web, estilo moderno.

## Requisitos previos

- Python 3.10+
- FFmpeg instalado y en el PATH  
  → Windows: https://ffmpeg.org/download.html  
  → macOS: `brew install ffmpeg`  
  → Linux: `sudo apt install ffmpeg`

## Instalación (1 solo comando)

```bash
pip install flask flask-cors yt-dlp
```

## Cómo ejecutar

```bash
python server.py
```

Luego abre tu navegador en: **http://localhost:5000**

## Estructura

```
ytdl-web/
├── server.py        ← Backend Flask (API + servidor de archivos)
├── index.html       ← Frontend (se sirve desde Flask)
├── requirements.txt ← Dependencias
└── downloads/       ← Carpeta creada automáticamente para los MP3
```

## Características

- ✅ Descarga videos individuales, Shorts y playlists completas
- ✅ Vista previa con thumbnail, título y canal antes de descargar
- ✅ Barra de progreso en tiempo real
- ✅ MP3 en calidad máxima (VBR 0)
- ✅ Los archivos se eliminan del servidor tras descargarse
- ✅ Playlists se guardan en subcarpeta con índice numérico
