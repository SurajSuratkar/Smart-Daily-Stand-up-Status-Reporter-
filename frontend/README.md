# Smart Stand-up Portal (React + Vite)

The frontend provides two views over the existing FastAPI service:

- **Employee portal:** submit a daily stand-up update.
- **Manager dashboard:** view today's summary, submissions, blockers, and risk signals.

## Requirements

- Node.js 20.19+ or 22.12+
- The FastAPI backend and MongoDB connection running locally

## Run locally

From the repository root:

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open http://localhost:5173.

The default API URL is http://127.0.0.1:8000. To change it, set `VITE_API_BASE_URL` in `frontend/.env`.

Start the backend separately from the repository root:

```powershell
.env\Scripts\Activate.ps1
uvicorn main:app --reload
```

## Build

```powershell
npm run build
```

## Current scope and security

This is the first UI milestone. The two views are navigation modes, **not authenticated roles**. The existing backend currently has no login, session, or role-based access control, so do not expose this app publicly or treat the manager view as private until authentication and authorization are implemented.

The API enables CORS for Vite's localhost origins by default. For deployment, set `FRONTEND_ORIGINS` in the backend environment to a comma-separated allowlist of trusted frontend origins.
