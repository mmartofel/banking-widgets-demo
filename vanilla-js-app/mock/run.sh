#!/bin/bash
set -e

# initiate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# upgrade pip and install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# run the FastAPI application with auto-reload
uvicorn mock_server:app \
  --host 0.0.0.0 \
  --port 8000 \
  --reload
