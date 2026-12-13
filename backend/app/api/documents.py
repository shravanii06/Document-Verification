from typing_extensions import Literal
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from app.services.auth import register_user, login_user, get_current_user
from fastapi import Depends
from pathlib import Path
from app.services.auth import require_admin

from app.config import UPLOAD_DIR
from app.db.documents import list_documents, update_verification_status
from app.services.documents import (
    DocumentNotFoundError,
    DuplicateDocumentError,
    InvalidDocumentError,
    delete_document as delete_document_service,
    get_document as get_document_service,
    upload_document as upload_document_service,
)


router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    user=Depends(get_current_user)
):
    content = await file.read(10 * 1024 * 1024 + 1)

    try:
        return upload_document_service(
            file.filename or "",
            content,
            user["id"]
        )
    except DuplicateDocumentError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except InvalidDocumentError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

@router.get("")
def get_documents(user=Depends(get_current_user)):
    user_id = None if user["role"] == "Admin" else user["id"]
    return list_documents(user_id=user_id)

@router.get("/{document_id}/preview")
def preview_document(
    document_id: int,
    user=Depends(get_current_user)
):
    user_id = None if user["role"] == "Admin" else user["id"]

    try:
        document = get_document_service(document_id, user_id)
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail="Document not found")

    stored_filename = document.get("stored_filename")

    if not stored_filename:
        raise HTTPException(status_code=404, detail="Document file not found")

    file_path = (UPLOAD_DIR / stored_filename).resolve()

    try:
        file_path.relative_to(UPLOAD_DIR.resolve())
    except ValueError:
        raise HTTPException(status_code=404, detail="Document file not found")

    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Document file not found")

    extension = Path(stored_filename).suffix.lower()

    media_types = {
        ".pdf": "application/pdf",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
    }

    media_type = media_types.get(extension)

    if not media_type:
        raise HTTPException(status_code=415, detail="Unsupported document type")

    return FileResponse(
        path=file_path,
        media_type=media_type,
        content_disposition_type="inline",
        filename=Path(document.get("filename") or stored_filename).name
    )

@router.get("/{document_id}")
def get_document(
    document_id: int,
    user=Depends(get_current_user)
):
    user_id = None if user["role"] == "Admin" else user["id"]

    try:
        return get_document_service(document_id, user_id)
    except DocumentNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
class ReviewDecision(BaseModel):
    verification_status: Literal["Verified", "Needs Review"]

  
@router.patch("/{document_id}/review")
def review_document(
    document_id: int,
    data: ReviewDecision,
    admin=Depends(require_admin)
):
    updated = update_verification_status(
        document_id,
        data.verification_status
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Document not found")

    return {
        "message": "Manual review decision saved successfully",
        "document_id": document_id,
        "verification_status": data.verification_status
    }
    
@router.delete("/{document_id}")
def delete_document(
    document_id: int,
    user=Depends(get_current_user)
):
    user_id = None if user["role"] == "Admin" else user["id"]

    try:
        delete_document_service(document_id, user_id)
    except DocumentNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    return {"message": "Document deleted successfully"}

auth_router = APIRouter(prefix="/auth", tags=["authentication"])


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    email: str
    password: str = Field(min_length=8)



class LoginRequest(BaseModel):
    email: str
    password: str

@auth_router.post("/register")
def register(data: RegisterRequest):
    return register_user(data.username, data.email, data.password)


@auth_router.post("/login")
def login(data: LoginRequest):
    return login_user(data.email, data.password)


@auth_router.get("/me")
def current_user(user=Depends(get_current_user)):
    return user
