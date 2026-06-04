# PRISM Web UI (Next.js 14 + Tailwind + Recharts)

Dark-theme dashboard for the 7-level interaction cascade, backed by the FastAPI bridge.

## Run
1. Start the API bridge (from PRISM/):
   `DATABASE_URL=postgresql://localhost/prism_db ./venv/bin/uvicorn src.api.app:app --port 8001`
2. Start the web app (from PRISM/web/):
   `npm install && npm run dev`  →  http://localhost:3000
   (Set `NEXT_PUBLIC_API` if the bridge is not on :8001.)

## Pages
Dashboard · Patient View · Interaction Checker · Signal Database ·
Emerging Substances · Population Risk · FAERS Explorer · Reports

The Interaction Checker demonstrates the Case-14 fix: select patient #14 and run the
comprehensive check — benzodiazepines + opioids returns **life_threatening**.
