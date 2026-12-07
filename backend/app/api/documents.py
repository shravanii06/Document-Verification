from fastapi import APIRouter, File, HTTPException, UploadFile

from app.db.documents import list_documents, update_manual_review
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
async def upload_document(file: UploadFile = File(...)):
    content = await file.read(10 * 1024 * 1024 + 1)
    try:
        return upload_document_service(file.filename or "", content)
    except InvalidDocumentError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except DuplicateDocumentError as error:
        raise HTTPException(status_code=409, detail=str(error))


@router.get("")
def get_documents():
    return list_documents()


@router.get("/{document_id}")
def get_document(document_id: int):
    try:
        return get_document_service(document_id)
    except DocumentNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.delete("/{document_id}")
def delete_document(document_id: int):
    try:
        delete_document_service(document_id)
    except DocumentNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    return {"message": "Document deleted successfully"}


@router.patch("/{document_id}/review")
def review_document(document_id: int, decision: str):
    try:
        updated = update_manual_review(document_id, decision)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    if not updated:
        raise HTTPException(status_code=404, detail="Document not found")

    return {
        "message": f"Document {decision.lower()} successfully",
        "manual_review_status": decision
    }

