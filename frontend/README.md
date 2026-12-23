# PredictGuard frontend

React + TypeScript interface for the PredictGuard FastAPI backend.

## Configuration

Copy `.env.example` to `.env` and set the backend URL:

```text
VITE_API_URL=http://127.0.0.1:8000
```

All HTTP requests are centralized in `src/Services/predictionApi.ts`.

## Commands

```powershell
npm install
npm run dev
npm test
npm run lint
npm run build
npm run preview
```

The backend must be running at `VITE_API_URL` for live predictions, history,
statistics, and health checks.
