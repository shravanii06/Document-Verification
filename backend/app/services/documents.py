import hashlib
import uuid
from datetime import datetime
from pathlib import Path
from io import BytesIO

import re
from datetime import datetime, date
import cv2
import numpy as np
import fitz
import pytesseract
from PIL import Image

from app.config import UPLOAD_DIR
from app.db import documents as document_repository
import json


MAX_FILE_SIZE = 10 * 1024 * 1024
ALLOWED_FILE_TYPES = {
    ".pdf": "pdf",
    ".jpg": "jpg",
    ".jpeg": "jpg",
    ".png": "png",
}


class InvalidDocumentError(Exception):
    pass


class DuplicateDocumentError(Exception):
    pass


class DocumentNotFoundError(Exception):
    pass


def _validate_document(extension: str, content: bytes) -> None:
    if extension not in ALLOWED_FILE_TYPES:
        raise InvalidDocumentError("Only PDF, JPG and PNG allowed")
    if not content:
        raise InvalidDocumentError("Empty file is not allowed")
    if len(content) > MAX_FILE_SIZE:
        raise InvalidDocumentError("Maximum file size is 10 MB")

    signatures = {
        ".pdf": (b"%PDF-",),
        ".jpg": (b"\xff\xd8\xff",),
        ".jpeg": (b"\xff\xd8\xff",),
        ".png": (b"\x89PNG\r\n\x1a\n",),
    }
    if not content.startswith(signatures[extension]):
        raise InvalidDocumentError("Invalid file content")


def upload_document(filename: str, content: bytes) -> dict:
    if not filename:
        raise InvalidDocumentError("Filename is required")

    original_filename = Path(filename).name
    extension = Path(original_filename).suffix.lower()
    _validate_document(extension, content)
    quality_result = analyze_document_quality(content)
    quality_issues = json.dumps(quality_result["issues"])
    extracted_text = extract_text(content, extension)
    expiry_result = detect_expiry_date(extracted_text)
    risk_result = analyze_document_risk(quality_result, expiry_result)
    person_name = extract_person_name(extracted_text)
    document_type = detect_document_type(extracted_text)
    print("DETECTED DOCUMENT TYPE:", document_type)
    print("RISK ANALYSIS:", risk_result)
    print("EXPIRY ANALYSIS:", expiry_result)
    print("DOCUMENT QUALITY:", quality_result)
    existing_documents = document_repository.list_documents()

    name_match_result = compare_person_names(
        person_name,
        existing_documents
        )
    verification_result = generate_verification_summary(
        quality_result,
        expiry_result,
        name_match_result
       )
    print("VERIFICATION SUMMARY:", verification_result)

    print("NAME MATCH ANALYSIS:", name_match_result)

    file_hash = hashlib.sha256(content).hexdigest()
    if document_repository.find_by_hash(file_hash):
        raise DuplicateDocumentError("This document is already uploaded")
    
    existing_visual_documents = (
        document_repository.get_documents_for_matching()
    )

    existing_visual_documents = prepare_existing_visual_hashes(
        existing_visual_documents
    )
    new_visual_hashes = generate_perceptual_hashes(content)

    stored_filename = str(uuid.uuid4()) + extension
    file_path = UPLOAD_DIR / stored_filename
    file_path.write_bytes(content)

    try:
        document_id = document_repository.create_document(
            filename=original_filename,
            stored_filename=stored_filename,
            file_type=extension,
            file_size=len(content),
            file_hash=file_hash,
            upload_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            status="Uploaded",
            extracted_text=extracted_text,
            quality=quality_result["quality"],
            blur_score=quality_result["blur_score"],
            brightness=quality_result["brightness"],
            quality_issues=quality_issues,
            person_name=person_name,
            document_type=document_type,
            verification_status=verification_result["verification_status"],
        )
    except Exception:
        file_path.unlink(missing_ok=True)
        raise

    document_repository.save_perceptual_hashes(
        document_id,
        json.dumps(new_visual_hashes)
    )

    visual_analysis = analyze_visual_duplicates(
        new_visual_hashes,
        existing_visual_documents
    )
    verification_result = generate_verification_summary(
        quality_result,
        expiry_result,
        name_match_result,
        visual_analysis
    )

    document_repository.update_verification_status(
        document_id,
        verification_result["verification_status"]
    )

    for match in visual_analysis["matches"]:
        document_repository.save_document_match(
            document_id=document_id,
            matched_document_id=match["document_id"],
            match_type="visual_similarity",
            similarity=match["similarity"],
            details=json.dumps(match)
        )

    return {
        "message": "Document uploaded successfully",
        "filename": original_filename,
        "status": "Uploaded",
        "extracted_text": extracted_text,
        "quality_analysis": quality_result,
        "expiry_analysis": expiry_result,
        "risk_analysis": risk_result,
        "person_name": person_name,
        "name_match_analysis": name_match_result,
        "verification_summary": verification_result,
        "visual_analysis": visual_analysis
    }

def get_document(document_id: int) -> dict:
    document = document_repository.get_document(document_id)
    if document is None:
        raise DocumentNotFoundError("Document not found")
    return document


def delete_document(document_id: int) -> None:
    stored_filename = document_repository.delete_document(document_id)
    if stored_filename is None:
        raise DocumentNotFoundError("Document not found")
    (UPLOAD_DIR / stored_filename).unlink(missing_ok=True)


def analyze_document_quality(content: bytes) -> dict:
    images = []

    if content.startswith(b"%PDF-"):
        pdf = fitz.open(stream=content, filetype="pdf")

        for page in pdf:
            pix = page.get_pixmap(dpi=200)
            image = Image.open(BytesIO(pix.tobytes("png")))
            images.append(image.convert("RGB"))

        pdf.close()

    else:
        image = Image.open(BytesIO(content)).convert("RGB")
        images.append(image)

    blur_scores = []
    brightness_scores = []

    for image in images:
        image_array = cv2.cvtColor(
            np.array(image),
            cv2.COLOR_RGB2BGR
        )

        gray = cv2.cvtColor(
            image_array,
            cv2.COLOR_BGR2GRAY
        )

        blur_score = cv2.Laplacian(
            gray, cv2.CV_64F
        ).var()

        brightness = gray.mean()

        blur_scores.append(blur_score)
        brightness_scores.append(brightness)

    blur_score = sum(blur_scores) / len(blur_scores)
    brightness = sum(brightness_scores) / len(brightness_scores)

    issues = []

    if blur_score < 100:
        issues.append("Document is blurry")

    if brightness < 70:
        issues.append("Document is too dark")
    elif brightness > 245:
        issues.append("Document is too bright")

    if len(issues) >= 2:
        quality = "Poor"
    elif issues:
        quality = "Medium"
    elif blur_score < 100:
        quality = "Poor"
    elif blur_score < 200:
        quality = "Medium"
    else:
        quality = "Good"

    return {
        "quality": quality,
        "blur_score": round(blur_score, 2),
        "brightness": round(float(brightness), 2),
        "issues": issues
    }

def extract_text(content: bytes, extension: str) -> str:
    extracted_text = ""

    if extension == ".pdf":
        pdf = fitz.open(stream=content, filetype="pdf")

        for page in pdf:
            pix = page.get_pixmap(dpi=200)
            image = Image.open(BytesIO(pix.tobytes("png")))
            extracted_text += pytesseract.image_to_string(image)

        pdf.close()

    else:
        image = Image.open(BytesIO(content))
        extracted_text = pytesseract.image_to_string(image)

    return extracted_text.strip()


def extract_qr_code(content: bytes) -> dict:
    images = []

    if content.startswith(b"%PDF-"):
        pdf = fitz.open(stream=content, filetype="pdf")

        try:
            for page in pdf:
                pix = page.get_pixmap(
                    dpi=200,
                    alpha=False
                )
                image = Image.open(
                    BytesIO(pix.tobytes("png"))
                ).convert("RGB")
                images.append(np.array(image))
        finally:
            pdf.close()

    else:
        image = Image.open(BytesIO(content)).convert("RGB")
        images.append(np.array(image))

    detector = cv2.QRCodeDetector()
    detected_codes = []

    for page_number, image in enumerate(images, start=1):
        success, decoded_info, points, _ = detector.detectAndDecodeMulti(image)
        if success:
            for data in decoded_info:
                if data:
                    detected_codes.append({
                        "page": page_number,
                        "data": data
                        })
                else:
                    data, points, _ = detector.detectAndDecode(image)

        if data:
            detected_codes.append({
            "page": page_number,
            "data": data
        })

        if data:
            detected_codes.append({
                "page": page_number,
                "data": data
            })

    return {
        "qr_found": bool(detected_codes),
        "qr_codes": detected_codes,
        "status": "QR Code Found" if detected_codes else "QR Code Not Found"
    }

def generate_perceptual_hashes(content: bytes) -> list:
    """Generate one visual fingerprint per document page."""
    images = []

    if content.startswith(b"%PDF-"):
        pdf = fitz.open(stream=content, filetype="pdf")

        try:
            for page in pdf:
                pix = page.get_pixmap(
                    dpi=150,
                    colorspace=fitz.csGRAY,
                    alpha=False
                )
                image = Image.open(
                    BytesIO(pix.tobytes("png"))
                ).convert("L")
                images.append(np.array(image))
        finally:
            pdf.close()

    else:
        image = Image.open(BytesIO(content)).convert("L")
        images.append(np.array(image))

    hashes = []

    for image in images:
        resized = cv2.resize(
            image,
            (32, 32),
            interpolation=cv2.INTER_AREA
        )

        dct = cv2.dct(np.float32(resized))
        low_frequency = dct[:8, :8]

        median = np.median(low_frequency.flatten()[1:])
        bits = low_frequency.flatten() > median

        hash_value = 0

        for bit in bits:
            hash_value = (hash_value << 1) | int(bit)

        hashes.append(f"{hash_value:016x}")

    return hashes


def compare_perceptual_hashes(
    hashes_a: list,
    hashes_b: list
) -> dict:
    """Compare page fingerprints of two documents."""
    if not hashes_a or not hashes_b:
        return {
            "similarity": 0.0,
            "matched_pages": 0
        }

    matched_pages = 0
    best_similarities = []

    for hash_a in hashes_a:
        similarities = []

        for hash_b in hashes_b:
            xor_value = int(hash_a, 16) ^ int(hash_b, 16)
            distance = bin(xor_value).count("1")

            similarities.append(1 - distance / 64)

        best_similarity = max(similarities)
        best_similarities.append(best_similarity)

        if best_similarity >= 0.90:
            matched_pages += 1

    average_similarity = (
        sum(best_similarities) / len(best_similarities)
    )

    return {
        "similarity": round(average_similarity * 100, 2),
        "matched_pages": matched_pages
    }


def analyze_visual_duplicates(new_hashes: list, existing_documents: list) -> dict:
    matches = []

    for document in existing_documents:
        stored_hashes = document.get("perceptual_hashes")

        if not stored_hashes:
            continue

        try:
            old_hashes = json.loads(stored_hashes)
        except (json.JSONDecodeError, TypeError):
            continue

        comparison = compare_perceptual_hashes(
            new_hashes,
            old_hashes
        )

        similarity = comparison["similarity"]

        if similarity >= 90:
            matches.append({
                "document_id": document["id"],
                "filename": document["filename"],
                "similarity": similarity,
                "matched_pages": comparison["matched_pages"]
            })

    matches.sort(
        key=lambda item: item["similarity"],
        reverse=True
    )

    return {
        "status": "Similar Documents Found" if matches else "No Similar Documents Found",
        "matches": matches
    }


def prepare_existing_visual_hashes(existing_documents: list) -> list:
    for document in existing_documents:
        stored_hashes = document.get("perceptual_hashes")

        # Reuse fingerprints if already available
        if stored_hashes:
            continue

        stored_filename = document.get("stored_filename")
        if not stored_filename:
            continue

        file_path = UPLOAD_DIR / stored_filename

        if not file_path.exists():
            continue

        try:
            content = file_path.read_bytes()
            hashes = generate_perceptual_hashes(content)

            document_repository.save_perceptual_hashes(
                document["id"],
                json.dumps(hashes)
            )

            document["perceptual_hashes"] = json.dumps(hashes)

        except Exception as error:
            print(
                f"Could not generate visual fingerprint for "
                f"document {document['id']}: {error}"
            )

    return existing_documents

def detect_document_type(extracted_text):
    if not extracted_text:
        return "Unknown"

    text = extracted_text.lower()

    if "offer letter" in text or "internship offer" in text:
        return "Offer Letter"

    elif "certificate" in text or "successfully completed" in text:
        return "Certificate"

    elif "marksheet" in text or "semester" in text:
        return "Marksheet"

    elif "aadhaar" in text or "identity card" in text:
        return "Identity Proof"

    return "Other"
def detect_expiry_date(extracted_text: str) -> dict:
    patterns = [
        r"(?:expiry date|date of expiry|expires on|valid until|valid till)\s*[:\-]?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
        r"(?:expiry date|date of expiry|expires on|valid until|valid till)\s*[:\-]?\s*(\d{4}[/-]\d{1,2}[/-]\d{1,2})",
    ]

    for pattern in patterns:
        match = re.search(pattern, extracted_text, re.IGNORECASE)

        if match:
            date_text = match.group(1)

            formats = [
                "%d/%m/%Y",
                "%d-%m-%Y",
                "%d/%m/%y",
                "%d-%m-%y",
                "%Y-%m-%d",
                "%Y/%m/%d",
            ]

            for date_format in formats:
                try:
                    expiry_date = datetime.strptime(
                        date_text, date_format
                    ).date()

                    return {
                        "expiry_date": expiry_date.isoformat(),
                        "status": "Expired" if expiry_date < date.today() else "Valid"
                    }
                except ValueError:
                    continue

    return {
        "expiry_date": None,
        "status": "Expiry Date Not Found"
    }

def analyze_document_risk(quality_result: dict, expiry_result: dict) -> dict:
    risk_score = 0
    risk_factors = []
    review_reasons = []

    if quality_result["quality"] == "Poor":
        review_reasons.append("Poor document quality")

    elif quality_result["quality"] == "Medium":
        review_reasons.append("Medium document quality")

    if expiry_result["status"] == "Expired":
        risk_score += 50
        risk_factors.append("Document has expired")

    elif expiry_result["status"] == "Expiry Date Not Found":
        review_reasons.append("Expiry date could not be identified")

    if risk_score >= 50:
        risk_level = "High"
    elif risk_score >= 20:
        risk_level = "Medium"
    else:
        risk_level = "Low"

    return {
        "risk_score": risk_score,
        "risk_level": risk_level,
        "risk_factors": risk_factors,
        "review_reasons": review_reasons
    }

def extract_person_name(extracted_text: str):
    import re

    if not extracted_text:
        return None

    pattern = (
        r"\b(?:student\s+name|candidate\s+name|full\s+name|name)\b"
        r"[ \t]*(?:[:\-][ \t]*|[ \t]+)"
        r"([^\r\n]+)"
    )

    match = re.search(pattern, extracted_text, re.IGNORECASE)

    if match:
        return match.group(1).strip()[:80]

    return None


def compare_person_names(person_name, existing_documents):
    if not person_name:
        return {
            "status": "Name Not Found",
            "matches": [],
            "mismatches": [],
            "note": "Name could not be extracted reliably."
        }

    current_name = person_name.strip().lower()
    matches = []

    for document in existing_documents:
        old_name = document.get("person_name")

        if not old_name:
            continue

        if old_name.strip().lower() == current_name:
            matches.append({
                "document_id": document.get("id"),
                "person_name": old_name,
                "filename": document.get("filename")
            })

    return {
        "status": "Same Name Found" if matches else "No Previous Match",
        "matches": matches,
        "mismatches": [],
        "note": "Different names are not treated as fraud."
    }

def generate_verification_summary(
    quality_result,
    expiry_result,
    name_match_result,
    visual_analysis=None
):
    issues = []
    information = []

    if quality_result["quality"] == "Poor":
        issues.append("Poor document quality - manual review required")
    elif quality_result["quality"] == "Medium":
        information.append("Document readability needs attention")

    if expiry_result["status"] == "Expired":
        issues.append("Document has expired")
    elif expiry_result["status"] == "Expiry Date Not Found":
        information.append("Expiry date could not be identified")

    if name_match_result["status"] == "Name Not Found":
        information.append("Person name could not be extracted")

    if visual_analysis and visual_analysis.get("matches"):
        issues.append("Similar previously uploaded document found")

    status = "Needs Review" if issues else "Verification Pending"

    return {
        "verification_status": status,
        "verification_issues": issues,
        "additional_information": information,
        "issuer_verification": "Not Independently Verified",
        "authenticity_confirmed": False
    }
