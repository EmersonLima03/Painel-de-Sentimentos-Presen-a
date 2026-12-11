# Preview / stream — auditoria read-only

## Como /debug/vision mostra vídeo

Em `app/static/debug_vision.html`:

```html
<img src="/debug/mjpeg?camera_id=cam-web&overlay=1&fps=15" />
```

Endpoint existente do produto: `GET /debug/mjpeg?camera_id=...&overlay=1&fps=...`  
Também existe: `GET /debug/snapshot` (JPEG único).

Requer flags do produto (`enable_debug_snapshot` / UI debug) — **não alteramos**.

## Decisão do monitor experimental

- **Reutiliza** o MJPEG existente via `<img src="http://127.0.0.1:8000/debug/mjpeg?...&fps=15">` (igual `/debug/vision`)
- Sem segunda abertura de webcam (`getUserMedia`)
- Sem segundo pipeline
- Sem endpoint novo no produto

Se o produto estiver OFF: vídeo = INDISPONÍVEL (esperado).
