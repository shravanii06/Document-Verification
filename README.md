# Document Verification System

A React and FastAPI application for uploading and managing documents. Uploads are
validated by file type, size, and signature, and duplicate file contents are
rejected by SHA-256 hash.

- **Frontend:** React with Vite
- **Backend:** Python with FastAPI
- **Database:** SQLite using Python's built-in `sqlite3` module

## Project layout

```text
.
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js
│   └── src/
│       ├── App.jsx
│       ├── main.jsx
│       └── styles.css
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py              # FastAPI app and middleware
│   │   ├── config.py            # Database and upload paths
│   │   ├── api/
│   │   │   └── documents.py     # HTTP routes and status mapping
│   │   ├── db/
│   │   │   └── documents.py     # SQLite persistence
│   │   └── services/
│   │       └── documents.py     # Validation and document workflows
│   └── tests/
└── .gitignore
```

## Prerequisites

- Python 3.9.12 or later
- Node.js and npm
- Tesseract and OpenCV dependencies are included for future OCR/image processing.

## Run the frontend

In PowerShell:

```powershell
cd frontend
npm install
npm run dev
```

Vite prints the local development URL after it starts.

## Run the backend

In PowerShell, from the project root:

```powershell
py -3.9 -m venv .venv # only if the project environment does not exist
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
python -m uvicorn app.main:app --reload --app-dir backend
```

The backend exposes a health endpoint at `http://127.0.0.1:8000/health` and API
documentation at `http://127.0.0.1:8000/docs`. The Vite development server proxies
the frontend's document requests to the backend.

The SQLite database remains at `backend/documents.db`; uploaded files are stored
in `backend/uploads/`.
