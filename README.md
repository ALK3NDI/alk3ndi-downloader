# ALK3NDI Downloader

A bilingual (English/Arabic), dark red/black video-link interface with a Python FastAPI backend powered by yt-dlp.

## Project layout

- `frontend/` — static website. Deploy this folder with GitHub Pages.
- `backend/` — API service. Deploy it separately on a Python/Docker host.

> GitHub Pages only serves static files. It cannot run yt-dlp or Python. The backend must be deployed separately.

## 1) Run the backend locally

Requirements: Python 3.11+ and FFmpeg installed and available on PATH.

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Health check: `http://localhost:8000/api/health`

## 2) Connect the frontend to the backend

Open `frontend/app.js` and replace the first line with your deployed API origin, for example:

```js
const API_BASE = "https://YOUR-BACKEND-HOST";
```

For local testing, use `http://localhost:8000`.

## 3) Publish the frontend with GitHub Pages

1. Create a GitHub repository named `alk3ndi-downloader`.
2. Upload the contents of this project to the repository root.
3. Open **Settings → Pages**.
4. Under Build and deployment, choose **Deploy from a branch**.
5. Select `main` and `/frontend` if the Pages configuration offers a folder selector. If it only offers `/root` or `/docs`, move/copy the contents of `frontend/` to `/docs` and select `/docs`.
6. Save and wait for the published URL.

Alternative: deploy the `frontend/` folder to Cloudflare Pages or another static host.

## 4) Deploy the backend

This repository includes `backend/Dockerfile`. On a Docker-capable host:

- Set the build context to `backend/` (or configure the service root directory to `backend`).
- Deploy using the Dockerfile.
- Set `CORS_ORIGINS` to the exact published frontend origin, e.g. `https://YOURNAME.github.io` (comma-separated origins are supported).
- Optional limits: `MAX_DURATION_SECONDS` (default 3600) and `MAX_FILE_MB` (default 500).
- Copy the backend service's public HTTPS URL into `API_BASE` in `frontend/app.js`, then commit the change.

## Notes and limitations

- yt-dlp supports many sites, but no tool can promise every website. Platform changes, regional restrictions, rate limits, and unsupported extractors can cause failures. Keep yt-dlp updated.
- This starter intentionally does not accept cookies, passwords, account sessions, proxies, private links, DRM-protected media, or live streams.
- Use only for public content you own or are authorized to download. Respect copyright and each site's terms.
- The backend validates public HTTP(S) destinations and has basic duration/file-size limits. For a public production service, add authentication/rate limiting, request quotas, monitoring, stricter egress/network controls, and a managed temporary-file cleanup policy before sharing it widely.
- Video files are streamed back to the visitor; they are not intended to be stored permanently by the service.
