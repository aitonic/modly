# Modly FastAPI Backend

Local backend service for Modly. On this Apple Silicon branch, the backend can be started directly and exposed as an HTTP API for pet-photo to colored-GLB generation.

## Setup

```bash
cd /Users/yyzhao/Documents/Code/modly/api
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

The verified model and extension paths are outside this repo:

```text
/Users/yyzhao/Documents/Modly/extensions
/Users/yyzhao/Documents/Modly/models
/Users/yyzhao/Documents/Modly/workspace
```

## Start

```bash
cd /Users/yyzhao/Documents/Code/modly/api
EXTENSIONS_DIR=/Users/yyzhao/Documents/Modly/extensions \
MODELS_DIR=/Users/yyzhao/Documents/Modly/models \
WORKSPACE_DIR=/Users/yyzhao/Documents/Modly/workspace \
./.venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8765
```

Use `http://127.0.0.1:8765` locally. Use the Mac's LAN IP and port `8765` from another machine on the same network.

## Verify

```bash
curl -sS http://127.0.0.1:8765/health
curl -sS http://127.0.0.1:8765/status/ready
curl -sS http://127.0.0.1:8765/model/all
```

Expected readiness:

```json
{ "ready": true }
```

## Generate A Colored GLB

```bash
curl -sS \
  -F "image=@/absolute/path/to/pet.jpg;type=image/jpeg" \
  http://127.0.0.1:8765/generate/from-image
```

Poll status:

```bash
curl -sS http://127.0.0.1:8765/generate/status/<job_id>
```

Expected final fields:

```json
{
  "status": "done",
  "output_url": "/workspace/Default/model.glb",
  "color_source": "texture",
  "device_used": "mps",
  "texture_has_alpha": true,
  "alpha_source": "matting",
  "material_alpha_mode": "BLEND"
}
```

Public pet generation requires real texture alpha by default. Black matte, white matte, mask-color-only, missing-texture, or darkened-material GLBs fail with `status: "error"`, `step: "Alpha validation failed"`, and no `output_url`.

The returned GLB is served at:

```text
http://127.0.0.1:8765/workspace/Default/model.glb
```

## API Documentation

See [../docs/backend-service-api.md](../docs/backend-service-api.md).
