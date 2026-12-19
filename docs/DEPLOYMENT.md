# FlowGuard AI — Deployment Instructions

## Option 1: Docker Compose (Recommended)

Run the entire stack (FastAPI + SQLite persistent volume + React built with Nginx reverse proxy) in one command:

```bash
docker compose up --build
```

- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000`
- Swagger Docs: `http://localhost:8000/docs`

---

## Option 2: Cloud Deployment (Render + Vercel)

### Backend on Render
1. Push this repository to GitHub.
2. In Render, create a **New Web Service** connected to the repo.
3. Configure:
   - **Root Directory:** `backend`
   - **Runtime:** Python 3.11
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Environment Variable:** `FLOWGUARD_DB_PATH=/tmp/flowguard.db` (or mount a Render Persistent Disk at `/var/data` and set `/var/data/flowguard.db`).
4. Copy the deployed backend URL (e.g. `https://flowguard-api.onrender.com`).

### Frontend on Vercel
1. In Vercel, import the same GitHub repository.
2. Configure:
   - **Framework Preset:** Vite
   - **Root Directory:** `frontend`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
   - **Environment Variable:** `VITE_API_BASE_URL=https://flowguard-api.onrender.com/api`
3. Update `allow_origins` in `backend/app/main.py` to include your Vercel domain.
4. Deploy!

---

## Option 3: Railway (Single Project)
- Deploy `Dockerfile.backend` and `Dockerfile.frontend` as two services in one Railway project.
- Add a persistent volume mounted at `/app/data` on the backend service.
- Set `VITE_API_BASE_URL` on the frontend build arguments to point to the backend's public `/api` URL.

---

## Production Notes
- Add authentication (e.g., JWT/OAuth) before exposing to untrusted users.
- Swap SQLite for PostgreSQL if deploying at multi-analyst enterprise scale.
- Restrict CORS origins to explicit domains in production.
