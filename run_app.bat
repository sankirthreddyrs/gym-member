@echo off
title Campus Gym Membership Manager Launcher

echo Starting FastAPI backend on http://127.0.0.1:8000 ...
start "Gym API (FastAPI)" cmd /k ".venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000"

timeout /t 2 /nobreak >nul

echo Starting Streamlit frontend on http://localhost:8501 ...
start "Gym Manager (Streamlit)" cmd /k ".venv\Scripts\python.exe -m streamlit run frontend/app.py --server.port 8501"

echo Both services launched in separate Command Prompt windows.
