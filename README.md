# PVIQ — Pavagada Renewable Energy Intelligence & Monitoring(Under Development)

A real-data renewable-energy intelligence dashboard for the Pavagada Solar Park case study (Tumakuru district, Karnataka, India). This project uses the TailAdmin React Free template as its UI foundation and replaces its demo dashboard with location-specific API integrations.

## Data integrity

- **Open-Meteo Forecast:** live/current model values and 7-day forecast for the fixed Pavagada coordinates.
- **Open-Meteo Historical Archive:** past hourly weather and solar radiation data (1–30 day query window).
- **PVGIS / European Commission JRC:** hourly PV model for a user-configurable system, based on historical meteorological data. Model output is explicitly not actual park generation.
- **NASA POWER:** optional hourly solar/climate dataset on demand.
- **CEA actual generation:** shown as a planned/unconnected source until a dependable published plant-level record is verified and integrated.
- **Supabase:** optional snapshot persistence for fetched weather. The service-role key stays in the backend.

No synthetic telemetry or fake plant output is included. If a data provider fails, the dashboard shows an error/empty state.

## Project structure

```text
├── src/                       React + TypeScript + Tailwind frontend
│   ├── App.tsx                 Dashboard pages, data fetching, charts, controls
│   ├── energy/energy.css        Theme tokens and dashboard UI styles
│   └── main.tsx                Application entry
├── backend/
│   ├── app/main.py             FastAPI data API and provider integrations
│   ├── sql/schema.sql          Supabase weather snapshots + generation records
│   ├── requirements.txt
│   ├── .env.example
│   └── Dockerfile
├── Dockerfile                 Frontend container
├── docker-compose.yml
└── nginx.conf
```

## Requirements
- Node.js 18+ and npm
- Python 3.10+
- Optional Supabase project for snapshot persistence and cloud generation-record storage

## Local development

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Backend API docs: http://localhost:8000/docs
Health check: http://localhost:8000/api/health

### 2. Frontend
In a second terminal from the project root:


```bash
npm install
npm run dev
```

Frontend: http://localhost:5173

Optional frontend `.env`:

```env
VITE_API_BASE_URL=http://localhost:8000
```

## Import actual generation records

On the **Actual Generation** page, import a source-backed CSV. Enter the report/source name and optional URL, then select the unit of the values in the file. Supported header examples are `date,generation_mwh`, `generation_date,actual_generation`, and `date,energy_mwh`. Dates accepted: `YYYY-MM-DD`, `YYYYMMDD`, and `DD/MM/YYYY`. The CSV must contain one row per date per source; duplicate dates in a single file are rejected. Imported values are converted to MWh and stored in browser local storage, and they are also upserted to Supabase when configured.

A blank import header is available at `data/actual-generation-import-template.csv`. It intentionally contains no example generation values.

## Supabase setup (optional)
1. Create a Supabase project.
2. Open the SQL Editor and execute `backend/sql/schema.sql`.
3. Copy the project URL and **server-side service role key** into `backend/.env`.
4. Never put the service-role key in a `VITE_*` frontend variable or commit it.
5. Restart the backend and check `/api/health` for `supabase_configured: true`.
6. Use `POST /api/persist/weather` to save a current forecast snapshot. `GET /api/persist/weather` lists recent saved snapshots. When Supabase is configured, the backend also starts a scheduled snapshot-ingestion loop (30 minutes by default; set `SNAPSHOT_INTERVAL_MINUTES` in backend `.env`, minimum 15 minutes). Snapshots store a compact current-weather payload rather than the full forecast arrays to limit database growth.


## Data APIs
- Open-Meteo Forecast: https://open-meteo.com/en/docs
- Open-Meteo Historical Archive: https://open-meteo.com/en/docs/historical-weather-api
- PVGIS JRC: https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/using-pvgis-5/api-non-interactive-service_en
- NASA POWER: https://power.larc.nasa.gov/

Provider limits, coverage, and usage terms apply. API responses can vary in freshness and temporal coverage. The application displays timestamps and data provenance wherever available.


### Backend endpoints

- `GET /api/health` — health and Supabase configuration status
- `GET /api/site` — fixed Pavagada case-study location
- `GET /api/weather` — Open-Meteo current and 7-day forecast
- `GET /api/history?days=7|14|30` — historical weather archive
- `GET /api/pvgis?peakpower=1000&loss=14&angle=15&aspect=0&year=2023` — PVGIS hourly simulation
- `GET /api/nasa-power` — NASA POWER hourly point dataset (30-day default)
- `GET /api/sources` — integration catalog and provenance notes
- `GET /api/actual-generation` — cloud records if Supabase is configured
- `POST /api/actual-generation/import` — validate/upsert imported daily generation records
- `POST /api/persist/weather` and `GET /api/persist/weather` — save/list weather snapshots

**Security note:** This is a portfolio/local prototype. Before public production deployment, add proper authentication/authorization and rate limiting to write endpoints, and review Supabase RLS and service-role handling.

## Docker

```bash
# Copy backend environment file first
cp backend/.env.example backend/.env
# Edit the backend .env as needed

docker compose up --build
```

- Web: http://localhost:8080
- API: http://localhost:8000
- API docs: http://localhost:8000/docs

## Limitations
- This is an independently developed analytical case-study application, not an operational SCADA system and does not connect to park inverters, plant sensors, or internal control networks.
- Plant capacity is contextual reference information; it is not used to fabricate real-time output.
- PVGIS output is a weather-based photovoltaic model, not actual Pavagada generation.
- NASA POWER is available through the backend on demand; it may return delayed historical datasets.
- CEA plant-level generation records are not integrated until source access and record semantics are verified.
- Alerts are weather/data-quality observations using simple configurable thresholds; they are not equipment protection alarms.

## Tests

Run the API smoke tests from the backend folder:

```bash
python -m unittest discover -s tests -v
```

## Build

```bash
npm run build
```

The free TailAdmin template license file is retained in `LICENSE.md`. Review it before commercial redistribution.
"# PVIQ-Pavagada-Renewable-Energy-Intelligence" 
"# PVIQ-Pavagada-Renewable-Energy-Intelligence" 

<img width="1918" height="880" alt="image" src="https://github.com/user-attachments/assets/6f12aae7-d687-489a-8224-0286be22f9cb" />

<img width="1918" height="898" alt="image" src="https://github.com/user-attachments/assets/bc2e044f-20a6-435b-a7b7-541ea7720125" />

## Author

Advait Hegde
