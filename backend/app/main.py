
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.documents import router as documents_router, auth_router
from app.db.documents import initialize_database

app = FastAPI(title="Document Verification System")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

initialize_database()
app.include_router(documents_router)
app.include_router(auth_router)


@app.get("/")
def home():
    return {"message": "Document Verification System is running"}


@app.get("/health")
def health():
    return {"status": "healthy"}
3