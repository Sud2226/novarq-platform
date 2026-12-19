# Deployment

## Topology
```
web (Next.js, :3000) ──► api (FastAPI, :8000) ──► Postgres
                                 │  └─► /media (local volume) or S3
                                 └─► Redis ◄── worker (Celery: render + publish + insights)
                                              ◄── beat  (Celery beat: scheduler tick every 60 s)
```
- Rendering is CPU-bound (OpenCV + FFmpeg) and takes about 1 minute per reel on 2 cores. Run workers with `--concurrency 1` per 2 vCPU and scale horizontally.
- API and workers must share media storage: either the same volume (as in compose) or S3.

## Docker Compose
```bash
cp .env.example .env    # set APP_SECRET_KEY, STUDIO_API_TOKEN, API_PUBLIC_URL, WEB_ORIGIN, storage, Instagram keys
docker compose up --build -d
docker compose logs -f worker
```
The API seeds the research database and series on first start. Set `SEED_ON_START=0` to disable that.

## Production checklist
- [ ] `APP_ENV=production`, a strong `APP_SECRET_KEY` (rotating it means reconnecting Instagram), and a strong `STUDIO_API_TOKEN` (enter it once in Settings in each browser).
- [ ] HTTPS in front of both services. `API_PUBLIC_URL` and `WEB_ORIGIN` are the public HTTPS origins.
- [ ] The Instagram OAuth redirect URI is registered as `<API_PUBLIC_URL>/api/instagram/callback`.
- [ ] Public media: an S3/R2 bucket (private bucket + presigned URLs works), or `PUBLIC_MEDIA_BASE_URL`. **Note:** `/media` on the API serves rendered files without auth so the studio can preview them. Put it behind your proxy's auth if unreleased reels must stay private, and use S3 for Instagram.
- [ ] Postgres backups. Tables are created on start; add Alembic before changing schemas.
- [ ] One `beat` process only, so the scheduler doesn't run twice. Job claiming is atomic anyway.
- [ ] Fonts: the backend image registers the bundled OFL fonts with fontconfig. If you build your own image, keep that step.
- [ ] Monitoring: watch `failed` publish jobs (dashboard KPI) and the `jobs` table for render failures.

## Without Docker
- API: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
- Render worker: `celery -A app.worker.celery_app worker -l info -Q render --concurrency 1`
- Publish worker: `celery -A app.worker.celery_app worker -l info -Q default --concurrency 2`
- Beat: `celery -A app.worker.celery_app beat -l info`
- Web: `NEXT_PUBLIC_API_URL=https://api.example.com npm run build && npm start`

If `REDIS_URL` is empty, jobs run in threads inside the API process and a dev scheduler thread ticks every 30 s. That's for single-machine use only.
