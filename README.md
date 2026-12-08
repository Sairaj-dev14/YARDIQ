# YARDIQ

Rule-based Yard & Dock Supervisor console with a React + Vite frontend and Vercel Python serverless API built on `yard_logic.py`.

## Architecture

- **Frontend (`src/`, `index.html`, `vite.config.js`, `package.json`)**: Responsive dark-industrial React + Vite dashboard. Persists active yard state in browser `localStorage` so the serverless backend remains stateless.
- **Backend (`api/index.py`, `yard_logic.py`)**: Stateless FastAPI serverless API for Vercel (`/api/*`) reusing `yard_logic.py` for priority/compatibility dock allocation, waiting-time estimation, FCFS vs YARDIQ comparison, breakdown recovery, and CSV validation.
- **Preserved Streamlit Prototype (`app.py`, `requirements-streamlit.txt`)**: Original local Streamlit prototype kept intact.

## Preserved Features

- Truck arrival queue management, filtering, and manual arrival logging with duplicate/ETA validation
- Smart dock allocation (trailer + cargo compatibility, `Urgent > Standard > Low` priority, ETA tie-breaking, tightest-fit dock scoring)
- Dock availability cards, completion, re-queueing, maintenance, and breakdown recovery with automatic reassignment
- CSV arrival upload with validation, error fallback to built-in sample data, and sample CSV download
- Waiting-time estimation, FCFS vs YARDIQ comparison, explainable dock selection rationale, and honest `SIMULATED` / `USER CSV` / `COMPUTED` indicators

## Local Setup

### 1. Full-Stack (React + Vite + FastAPI)

Requires Python 3.12+ and Node.js 22+:

```bash
python -m pip install -r requirements.txt
npm install
```

Run the Python API and Vite frontend in two terminals:

```bash
python -m uvicorn api.index:app --reload --port 8000
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` to `http://127.0.0.1:8000`.

### 2. Original Streamlit App (Optional)

```bash
python -m pip install -r requirements-streamlit.txt
python -m streamlit run app.py
```

## Tests

```bash
python -m unittest discover -s tests -v
```

## Vercel Deployment (from GitHub `main`)

1. Push the `main` branch to GitHub (`Sairaj-dev14/YARDIQ`).
2. In Vercel, click **Add New... -> Project** and import the GitHub repository (`main` branch).
3. Leave framework preset as **Vite** (Vercel reads `package.json`, `vercel.json`, `api/index.py`, and `requirements.txt` automatically).
4. Click **Deploy** (no environment variables or external database required).

## UI Redesign (`ui-redesign` branch)

The frontend is organized as a six-view operations console (Overview, Docks, Truck Queue, Smart Allocation, Analytics, Activity), with hash routing (`#docks`, `#queue`, ...) and a bottom tab bar on mobile. It uses only the existing `/api/*` endpoints through `src/api.js` (plus the existing `/api/check-compatibility`, now wrapped as `checkCompatibility`). No allocation logic was added to the frontend.

- **Activity history** is a client-side session log (kept in `localStorage`, key `yardiq_activity_v1`) built from the `events`/`message` fields the API already returns. The API is stateless, so there is no server-side history.
- Wait, turnaround and FCFS comparison figures are labelled as estimates; they come straight from `yard_logic.py`.
