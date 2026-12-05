# FinTrack AI
Advanced personal finance dashboard built with React + Vite and Flask + SQLite.

## Run backend (Terminal 1)
```powershell
cd FinTrack_AI\backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```
Backend: http://127.0.0.1:5000

## Run frontend (Terminal 2)
```powershell
cd FinTrack_AI\frontend
npm install
npm run dev
```
Frontend: http://localhost:5173

CSV columns: date,description,amount,type,category. Type must be income or expense.
