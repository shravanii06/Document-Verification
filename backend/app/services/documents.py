import hashlib
import uuid
from datetime import datetime, date
from pathlib import Path
from io import BytesIO
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

import re
import cv2
import numpy as np
import fitz
import pytesseract
from PIL import Image

from app.config import UPLOAD_DIR
from app.db import documents as document_repository
import json
def analyze_tampering_indicators(content: bytes, extension: str) -> dict:
    """Run heuristic PDF structural screening or JPEG ELA.

    These indicators support manual review; they do not prove tampering
    or establish document authenticity.
    """

    if extension.lower() == ".pdf":
        try:
            pdf = fitz.open(stream=content, filetype="pdf")

            total_pages = len(pdf)
            total_images = 0
            font_sizes = []
            page_details = []
            
            for page_number, page in enumerate(pdf, start=1):
                page_images = len(page.get_images(full=True))
                total_images += page_images

                page_font_sizes = []

                page_data = page.get_text("dict")

                for block in page_data.get("blocks", []):
                    for line in block.get("lines", []):
                        for span in line.get("spans", []):
                            font_size = span.get("size", 0)
                            if font_size > 0:
                                font_sizes.append(font_size)
                                page_font_sizes.append(font_size)

                page_details.append({
                    "page": page_number,
                    "image_count": page_images,
                    "text_span_count": len(page_font_sizes)
                })

            pdf_metadata = pdf.metadata or {}

            unusual_font_spans = 0

            if len(font_sizes) >= 5:
                median_font_size = float(np.median(font_sizes))

                for size in font_sizes:
                    if size > median_font_size * 2.5 or size < median_font_size * 0.4:
                        unusual_font_spans += 1

            findings = [
                f"PDF contains {total_pages} page(s).",
                f"PDF contains {total_images} embedded image(s).",
                f"PDF contains {len(font_sizes)} text span(s).",
                f"{unusual_font_spans} text span(s) have unusual font sizes."
            ]

            if not pdf_metadata.get("author"):
                findings.append("PDF author metadata is unavailable.")

            pdf.close()

            return {
                "status": "Screening Completed",
                "method": "PDF Structural Screening",
                "score": unusual_font_spans,
                "mean_difference": None,
                "max_difference": None,
                "findings": findings,
                "page_details": page_details,
                "metadata": {
                    "title": pdf_metadata.get("title"),
                    "author": pdf_metadata.get("author"),
                    "creator": pdf_metadata.get("creator"),
                    "producer": pdf_metadata.get("producer")
                },
                "limitations": (
                    "Font-size variations and metadata gaps can occur naturally. "
                    "These structural indicators do not prove tampering or authenticity."
                )
            }

        except Exception:
            return {
                "status": "Analysis Failed",
                "method": "PDF Structural Screening",
                "score": None,
                "mean_difference": None,
                "max_difference": None,
                "findings": ["The PDF structure could not be analyzed."],
                "limitations": "No conclusion can be drawn."
            }

    if extension.lower() not in {".jpg", ".jpeg"}:
        return {
            "status": "Not Available",
            "method": "ELA",
            "score": None,
            "mean_difference": None,
            "max_difference": None,
            "findings": [
                "Screening is currently supported only for PDF and JPEG files."
            ],
            "limitations": "No conclusion can be made for this file format."
        }

    try:
        original = Image.open(BytesIO(content)).convert("RGB")

        recompressed_buffer = BytesIO()
        original.save(
            recompressed_buffer,
            format="JPEG",
            quality=90
        )
        recompressed_buffer.seek(0)

        recompressed = Image.open(
            recompressed_buffer
        ).convert("RGB")

        original_array = np.asarray(original, dtype=np.int16)
        recompressed_array = np.asarray(
            recompressed,
            dtype=np.int16
        )

        difference = np.abs(
            original_array - recompressed_array
        )

        mean_difference = float(np.mean(difference))
        max_difference = int(np.max(difference))

        return {
            "status": "Screening Completed",
            "method": "Error Level Analysis (ELA)",
            "score": round(mean_difference, 3),
            "mean_difference": round(mean_difference, 3),
            "max_difference": max_difference,
            "findings": [
                "JPEG recompression difference was measured.",
                "Local compression inconsistencies require further forensic analysis."
            ],
            "limitations": (
                "ELA differences can occur naturally due to compression, "
                "image quality, and editing history. This result does not "
                "confirm document tampering or authenticity."
            )
        }

    except Exception:
        return {
            "status": "Analysis Failed",
            "method": "Error Level Analysis (ELA)",
            "score": None,
            "mean_difference": None,
            "max_difference": None,
            "findings": ["The image could not be analyzed."],
            "limitations": "No conclusion can be drawn."
        }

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


def upload_document(filename: str, content: bytes, user_id: int) -> dict:
    if not filename:
        raise InvalidDocumentError("Filename is required")

    original_filename = Path(filename).name
    extension = Path(original_filename).suffix.lower()
    _validate_document(extension, content)
    quality_result = analyze_document_quality(content)
    tamper_result = analyze_tampering_indicators(content, extension)
    tamper_analysis_json = json.dumps(tamper_result)
    quality_issues = json.dumps(quality_result["issues"])
    extracted_text = extract_text(content, extension)
    ocr_confidence = analyze_ocr_confidence(content, extension)
    qr_result = extract_qr_code(content)
    qr_code_data = json.dumps([
        {
            "page": qr["page"],
            "data": qr["data"]
        }
        for qr in qr_result["qr_codes"]
    ])

    qr_verification_status = qr_result["status"]
    expiry_result = detect_expiry_date(extracted_text)
    person_name = extract_person_name(extracted_text)
    document_type = detect_document_type(extracted_text)
    print("DETECTED DOCUMENT TYPE:", document_type)
    print("EXPIRY ANALYSIS:", expiry_result)
    print("DOCUMENT QUALITY:", quality_result)
    existing_documents = document_repository.list_documents(user_id=user_id)

    name_match_result = compare_person_names(
        person_name,
        existing_documents
        )
    verification_result = generate_verification_summary(
        quality_result,
        expiry_result,
        name_match_result,
        qr_result=qr_result,
        extracted_text=extracted_text,
        tamper_result=tamper_result
        )
    print("VERIFICATION SUMMARY:", verification_result)

    print("NAME MATCH ANALYSIS:", name_match_result)

    file_hash = hashlib.sha256(content).hexdigest()
    if document_repository.find_by_hash(file_hash, user_id):
        raise DuplicateDocumentError("This document is already uploaded")
    
    existing_visual_documents = (
        document_repository.get_documents_for_matching(user_id=user_id)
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
            user_id=user_id,
            document_type=document_type,
            verification_status=verification_result["verification_status"],
            qr_code_data=qr_code_data,
            qr_verification_status=qr_verification_status,
            tamper_analysis=tamper_analysis_json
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
    text_comparison = analyze_document_text_differences(
        extracted_text,
        existing_visual_documents
    )
    important_field_analysis = analyze_important_field_changes(
         extracted_text,
         existing_visual_documents
    )

    # Correlate all comparison results using the same previous document ID.
    visual_matches = visual_analysis.get("matches", [])
    text_matches = text_comparison.get("matches", [])
    field_matches = important_field_analysis.get("matches", [])

    visual_by_id = {
        item.get("document_id"): item
        for item in visual_matches
        if item.get("document_id") is not None
    }
    text_by_id = {
        item.get("document_id"): item
        for item in text_matches
        if item.get("document_id") is not None
    }
    fields_by_id = {
        item.get("document_id"): item
        for item in field_matches
        if item.get("document_id") is not None
    }

    previous_document_ids = sorted(
        set(visual_by_id) | set(text_by_id) | set(fields_by_id)
    )
    combined_matches = []

    for previous_id in previous_document_ids:
        visual_match = visual_by_id.get(previous_id)
        text_match = text_by_id.get(previous_id)
        field_match = fields_by_id.get(previous_id)

        field_changes = (
            field_match.get("changes", []) if field_match else []
        )
        text_differences = (
            text_match.get("differences", []) if text_match else []
        )
        visual_found = visual_match is not None
        text_found = text_match is not None
        fields_changed = bool(field_changes)
        review_recommended = fields_changed or (
            visual_found and text_found and bool(text_differences)
        )

        reference = visual_match or text_match or field_match or {}
        combined_matches.append({
            "document_id": previous_id,
            "filename": reference.get("filename", "Unknown"),
            "visual_similarity": (
                visual_match.get("similarity") if visual_match else None
            ),
            "matched_pages": (
                visual_match.get("matched_pages") if visual_match else None
            ),
            "page_coverage": (
                visual_match.get("page_coverage") if visual_match else None
            ),
            "text_similarity": (
                text_match.get("text_similarity") if text_match else None
            ),
            "text_differences": text_differences,
            "important_field_changes": field_changes,
            "identity_match": (
                field_match.get("identity_match") if field_match else None
            ),
            "visual_match_found": visual_found,
            "text_match_found": text_found,
            "important_changes_found": fields_changed,
            "review_recommended": review_recommended,
            "assessment": (
                "Review Recommended" if review_recommended
                else "Similarity Indicator Only"
            )
        })

    mutation_analysis = {
        "status": "Analysis Generated",
        "matches": combined_matches,
        "visual_analysis": visual_analysis,
        "text_comparison": text_comparison,
        "important_field_changes": important_field_analysis,
        "template_matches_ignored": important_field_analysis.get(
            "template_matches_ignored", []
        ),
        "explanation": (
            "Visual similarity, OCR text differences and identity-linked "
            "field changes are correlated by previous document ID. A review "
            "indicator is not proof of tampering or fraud."
        )
    }

    risk_result = analyze_document_risk(
        quality_result,
        expiry_result,
        visual_analysis,
        qr_result,
        important_field_analysis=important_field_analysis,
        tamper_result=tamper_result
    )
    print("RISK ANALYSIS:", risk_result)

    verification_result = generate_verification_summary(
        quality_result,
        expiry_result,
        name_match_result,
        visual_analysis,
        qr_result=qr_result,
        extracted_text=extracted_text,
        important_field_analysis=important_field_analysis,
        tamper_result=tamper_result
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
        "tamper_analysis": tamper_result,
        "expiry_analysis": expiry_result,
        "risk_analysis": risk_result,
        "person_name": person_name,
        "document_type": document_type,
        "name_match_analysis": name_match_result,
        "verification_summary": verification_result,
        "visual_analysis": visual_analysis,
        "text_comparison": text_comparison,
        "ocr_confidence": ocr_confidence,
        "important_field_analysis": important_field_analysis,
        "mutation_analysis": mutation_analysis,
        "qr_analysis": {
            "status": qr_verification_status,
            "count": len(qr_result["qr_codes"]),
            "pages": sorted(set(
                qr["page"] for qr in qr_result["qr_codes"]
            ))
        }
    }

def get_document(document_id: int, user_id=None) -> dict:
    document = document_repository.get_document(document_id, user_id)

    if document is None:
        raise DocumentNotFoundError("Document not found")

    return document


def delete_document(document_id: int, user_id=None) -> None:
    stored_filename = document_repository.delete_document(
        document_id, user_id
    )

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


def analyze_ocr_confidence(content: bytes, extension: str) -> dict:
    """Calculate average OCR word confidence across document pages."""

    confidence_scores = []
    total_words = 0
    low_confidence_words = 0

    def analyze_image(image):
        nonlocal total_words, low_confidence_words

        data = pytesseract.image_to_data(
            image,
            output_type=pytesseract.Output.DICT
        )

        for word, confidence in zip(data["text"], data["conf"]):
            if not word.strip():
                continue

            try:
                score = float(confidence)
            except (TypeError, ValueError):
                continue

            if score < 0:
                continue

            total_words += 1
            confidence_scores.append(score)

            if score < 60:
                low_confidence_words += 1

    if extension == ".pdf":
        pdf = fitz.open(stream=content, filetype="pdf")

        try:
            for page in pdf:
                pix = page.get_pixmap(dpi=200)
                image = Image.open(
                    BytesIO(pix.tobytes("png"))
                )
                analyze_image(image)
        finally:
            pdf.close()

    else:
        image = Image.open(BytesIO(content))
        analyze_image(image)

    average_confidence = (
        sum(confidence_scores) / len(confidence_scores)
        if confidence_scores else 0
    )

    if average_confidence >= 80:
        status = "High"
    elif average_confidence >= 60:
        status = "Medium"
    else:
        status = "Low"

    return {
        "average_confidence": round(average_confidence, 2),
        "total_words": total_words,
        "low_confidence_words": low_confidence_words,
        "status": status,
        "message": (
            "OCR confidence is an estimate of text recognition quality, "
            "not document authenticity."
        )
    }

def _decode_qr_from_image(
    image: np.ndarray,
    page_number: int,
    detected_codes: list,
    seen_codes: set
) -> None:
    """Decode one or multiple QR codes from an image."""

    detector = cv2.QRCodeDetector()

    candidates = [image]

    # Grayscale preprocessing
    if len(image.shape) == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        candidates.append(gray)
    else:
        gray = image

    threshold = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        10
    )
    candidates.append(threshold)

    for candidate in candidates:
        try:
            success, decoded_info, points, _ = (
                detector.detectAndDecodeMulti(candidate)
            )

            if success and decoded_info:
                for data in decoded_info:
                    if data:
                        key = (page_number, data)

                        if key not in seen_codes:
                            seen_codes.add(key)
                            detected_codes.append({
                                "page": page_number,
                                "data": data
                            })

        except cv2.error:
            pass

        try:
            data, points, _ = detector.detectAndDecode(candidate)

            if data:
                key = (page_number, data)

                if key not in seen_codes:
                    seen_codes.add(key)
                    detected_codes.append({
                        "page": page_number,
                        "data": data
                    })

        except cv2.error:
            pass


def extract_qr_code(content: bytes) -> dict:
    detected_codes = []
    seen_codes = set()

    if content.startswith(b"%PDF-"):
        pdf = fitz.open(stream=content, filetype="pdf")

        try:
            for page_number, page in enumerate(pdf, start=1):
                pix = page.get_pixmap(
                    dpi=300,
                    alpha=False
                )

                image = np.array(
                    Image.open(
                        BytesIO(pix.tobytes("png"))
                    ).convert("RGB")
                )

                _decode_qr_from_image(
                    image,
                    page_number,
                    detected_codes,
                    seen_codes
                )
                height, width = image.shape[:2]

                for rows, columns in [(2, 2), (3, 3)]:
                    tile_height = int(height / rows)
                    tile_width = int(width / columns)

                    for row in range(rows):
                        for column in range(columns):

                            y1 = max(
                                0,
                                int(row * tile_height - tile_height * 0.15)
                            )
                            x1 = max(
                                0,
                                int(column * tile_width - tile_width * 0.15)
                            )

                            y2 = min(
                                height,
                                int((row + 1) * tile_height + tile_height * 0.15)
                            )
                            x2 = min(
                                width,
                                int((column + 1) * tile_width + tile_width * 0.15)
                            )

                            tile = image[y1:y2, x1:x2]

                            if tile.size:
                                _decode_qr_from_image(
                                    tile,
                                    page_number,
                                    detected_codes,
                                    seen_codes
                                )
                labels = [
                    "Scan to Verify",
                    "Scan to Verify QR",
                    "Scan QR",
                    "Verify QR",
                    "QR Code",
                    "Scan Here"
                ]

                for label_text in labels:
                    label_positions = page.search_for(label_text)

                    for label in label_positions:

                        region = fitz.Rect(
                            max(0, label.x0 - 60),
                            max(0, label.y0 - 30),
                            min(page.rect.width, label.x1 + 60),
                            min(page.rect.height, label.y1 + 180)
                        )

                        cropped_pix = page.get_pixmap(
                            matrix=fitz.Matrix(5, 5),
                            clip=region,
                            alpha=False
                        )

                        cropped_image = np.array(
                            Image.open(
                                BytesIO(cropped_pix.tobytes("png"))
                            ).convert("RGB")
                        )

                        _decode_qr_from_image(
                            cropped_image,
                            page_number,
                            detected_codes,
                            seen_codes
                        )

        finally:
            pdf.close()

    else:
        image = np.array(
            Image.open(BytesIO(content)).convert("RGB")
        )

        _decode_qr_from_image(
            image,
            1,
            detected_codes,
            seen_codes
        )

    return {
        "qr_found": bool(detected_codes),
        "qr_codes": detected_codes,
        "status": (
            "QR Code Found"
            if detected_codes
            else "QR Code Not Found"
        )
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
    """
    Detect visually similar or potentially modified copies using
    one-to-one page fingerprint matching.
    """

    matches = []

    for document in existing_documents:
        stored_hashes = document.get("perceptual_hashes")

        if not stored_hashes:
            continue

        try:
            old_hashes = json.loads(stored_hashes)
        except (json.JSONDecodeError, TypeError):
            continue

        if not isinstance(old_hashes, list) or not old_hashes:
            continue

        if not new_hashes:
            continue

        # Generate all valid page-to-page comparisons.
        candidates = []

        for new_index, new_hash in enumerate(new_hashes):
            for old_index, old_hash in enumerate(old_hashes):
                try:
                    xor_value = int(new_hash, 16) ^ int(old_hash, 16)
                    distance = bin(xor_value).count("1")
                    similarity = round((1 - distance / 64) * 100, 2)

                    candidates.append({
                        "current_page": new_index + 1,
                        "previous_page": old_index + 1,
                        "similarity": similarity
                    })
                except (ValueError, TypeError):
                    continue

        # Highest similarity pairs are selected first.
        candidates.sort(
            key=lambda item: item["similarity"],
            reverse=True
        )

        used_current_pages = set()
        used_previous_pages = set()
        selected_pairs = []

        for candidate in candidates:
            current_page = candidate["current_page"]
            previous_page = candidate["previous_page"]

            if (
                current_page in used_current_pages
                or previous_page in used_previous_pages
            ):
                continue

            used_current_pages.add(current_page)
            used_previous_pages.add(previous_page)
            selected_pairs.append(candidate)

        # Report every current page, including unmatched pages.
        page_comparisons = []

        selected_by_current = {
            item["current_page"]: item
            for item in selected_pairs
        }

        for page_number in range(1, len(new_hashes) + 1):
            best_match = selected_by_current.get(page_number)

            if best_match:
                similarity = best_match["similarity"]

                page_comparisons.append({
                    "current_page": page_number,
                    "previous_page": best_match["previous_page"],
                    "similarity": similarity,
                    "comparison": (
                        "Highly Similar"
                        if similarity >= 95
                        else "Similar"
                        if similarity >= 90
                        else "Low Similarity"
                    )
                })
            else:
                page_comparisons.append({
                    "current_page": page_number,
                    "previous_page": None,
                    "similarity": 0.0,
                    "comparison": "No Matching Page"
                })

        matched_pages = len(selected_pairs)

        page_coverage = round(
            matched_pages / max(len(new_hashes), len(old_hashes)) * 100,
            2
        )

        average_similarity = (
            sum(item["similarity"] for item in selected_pairs)
            / matched_pages
            if matched_pages else 0
        )

        # Account for missing or additional pages.
        overall_similarity = round(
            average_similarity * page_coverage / 100,
            2
        )

        if overall_similarity < 90:
            continue

        page_count_match = len(new_hashes) == len(old_hashes)

        if overall_similarity >= 95 and page_count_match:
            match_type = "Highly Similar"
        else:
            match_type = "Potentially Similar"

        alteration_review = (
            "Review Recommended"
            if overall_similarity < 98 or not page_count_match
            else "No Major Visual Difference Detected"
        )

        matches.append({
            "document_id": document["id"],
            "filename": document["filename"],
            "similarity": overall_similarity,
            "matched_pages": matched_pages,
            "page_coverage": page_coverage,
            "page_count_match": page_count_match,
            "match_type": match_type,
            "alteration_review": alteration_review,
            "page_comparisons": page_comparisons,
            "comparison_method": "One-to-one Perceptual Hash (DCT)",
            "explanation": (
                f"{matched_pages} page(s) matched one-to-one across "
                f"{len(new_hashes)} current and {len(old_hashes)} previous "
                f"page(s). Page coverage: {page_coverage}%."
            ),
            "limitations": (
                "Visual similarity cannot establish document identity or "
                "prove tampering. Text differences, metadata and issuer "
                "verification must be evaluated separately."
            )
        })

    matches.sort(
        key=lambda item: item["similarity"],
        reverse=True
    )

    return {
        "status": (
            "Similar Documents Found"
            if matches else "No Similar Documents Found"
        ),
        "matches": matches,
        "method": "One-to-one page-level perceptual hash comparison",
        "limitations": (
            "This is a visual similarity screening result, not proof "
            "of document tampering or authenticity."
        )
    }

from difflib import SequenceMatcher


def analyze_document_text_differences(
    current_text: str,
    existing_documents: list
) -> dict:
    """Compare normalized OCR words and ignore common download metadata."""

    import re

    if not current_text or not current_text.strip():
        return {
            "status": "Not Available",
            "matches": [],
            "message": "Current document text is unavailable."
        }

    def normalize_ocr_text(text):
        text = text.lower()

        # Remove browser and download metadata.
        text = re.sub(
            r"browser\s*:\s*[^|]*(?:\|\s*downloaded\s+on\s*:\s*[^|]*)?",
            " ",
            text,
            flags=re.IGNORECASE
        )

        # Remove IP address and device metadata.
        text = re.sub(
            r"ip\s*:\s*[\d.]+\s*\|\s*device\s*:\s*[a-z0-9_-]+",
            " ",
            text,
            flags=re.IGNORECASE
        )

        # Remove standalone page numbers.
        text = re.sub(
            r"\bpage\s+\d+\b",
            " ",
            text,
            flags=re.IGNORECASE
        )

        # Convert OCR text into comparable words.
        tokens = re.findall(r"[a-z0-9]+", text)

        return tokens

    current_tokens = normalize_ocr_text(current_text)

    if not current_tokens:
        return {
            "status": "Not Available",
            "matches": [],
            "message": "No usable OCR words were found."
        }

    results = []

    for document in existing_documents:
        previous_text = document.get("extracted_text")

        if not previous_text or not previous_text.strip():
            continue

        previous_tokens = normalize_ocr_text(previous_text)

        if not previous_tokens:
            continue

        matcher = SequenceMatcher(
            None,
            previous_tokens,
            current_tokens,
            autojunk=False
        )

        similarity = matcher.ratio() * 100

        if similarity < 70:
            continue

        differences = []

        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                continue

            # Include nearby words to make changes easier to understand.
            previous_start = max(0, i1 - 4)
            previous_end = min(len(previous_tokens), i2 + 4)

            current_start = max(0, j1 - 4)
            current_end = min(len(current_tokens), j2 + 4)

            previous_snippet = " ".join(
                previous_tokens[previous_start:previous_end]
            )

            current_snippet = " ".join(
                current_tokens[current_start:current_end]
            )

            differences.append({
                "change_type": tag,
                "previous_text": previous_snippet[:500],
                "current_text": current_snippet[:500]
            })

        if differences:
            results.append({
                "document_id": document.get("id"),
                "filename": document.get("filename", "Unknown"),
                "text_similarity": round(similarity, 2),
                "differences_count": len(differences),
                "differences": differences[:50]
            })

    results.sort(
        key=lambda item: item["text_similarity"],
        reverse=True
    )

    return {
        "status": "Comparison Completed",
        "matches": results,
        "comparison_method": "Normalized word-level comparison",
        "message": (
            "OCR text was normalized before comparison. "
            "Common download metadata, spacing and line breaks "
            "are excluded where identifiable. Remaining differences "
            "are indicators, not proof of document tampering."
        )
    }

def extract_important_document_fields(text: str) -> dict:
    """Extract important labelled fields from OCR text."""

    if not text:
        return {}

    patterns = {
        "Person Name": (
            r"(?im)^\s*(?:student\s+name|candidate\s+name|"
            r"applicant\s+name)\s*[:=\-]\s*(.+)$"
        ),
        "Internship Duration": (
            r"(?im)^\s*(?:internship\s+duration|"
            r"duration\s+of\s+internship)\s*[:=\-]*\s*(.+)$"
        ),
        "Reference Number": (
            r"(?im)^\s*(?:ref(?:erence)?\s*(?:no|number)|"
            r"application\s*(?:no|number)|"
            r"certificate\s*(?:no|number))\s*[:#=\-]?\s*([A-Z0-9/-]+)"
        ),
        "Issue Date": (
            r"(?im)^\s*(?:issue\s+date|date\s+of\s+issue)\s*[:=\-]\s*(.+)$"
        ),
        "Expiry Date": (
            r"(?im)^\s*(?:expiry\s+date|expiration\s+date|"
            r"valid\s+until|valid\s+through)\s*[:=\-]\s*(.+)$"
        ),
        "Email": (
            r"(?i)\b([A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,})\b"
            ),
        "Phone Number": (
            r"(?im)^\s*(?:phone|mobile|contact\s+number)\s*[:=\-]\s*"
            r"([+0-9][0-9 ()-]{7,})"
        ),
        "Percentage / Marks": (
            r"(?im)^\s*(?:percentage|score|marks|overall\s+score)\s*"
            r"[:=\-]\s*(.+)$"
        ),
        "Salary / Stipend": (
            r"(?im)^\s*(?:salary|stipend|annual\s+package|ctc)\s*"
            r"[:=\-]\s*(.+)$"
        )
    }

    extracted = {}

    for field, pattern in patterns.items():
        match = re.search(pattern, text)

        if match:
            value = re.sub(r"\s+", " ", match.group(1)).strip()
            value = value.strip(" :-=|")

            if value:
                extracted[field] = value[:200]

    return extracted


def analyze_important_field_changes(
    current_text: str,
    existing_documents: list
) -> dict:
    """Compare important fields only when document identity is comparable."""

    if not current_text or not current_text.strip():
        return {
            "status": "Not Available",
            "current_fields": {},
            "matches": [],
            "template_matches_ignored": [],
            "message": "Current document OCR text is unavailable."
        }

    current_fields = extract_important_document_fields(current_text)
    results = []
    ignored_matches = []

    def normalize(value):
        return re.sub(r"[^a-z0-9]", "", str(value).lower())

    current_name = normalize(current_fields.get("Person Name", ""))
    current_reference = normalize(
        current_fields.get("Reference Number", "")
    )

    for document in existing_documents:
        previous_text = document.get("extracted_text")

        if not previous_text or not previous_text.strip():
            continue

        similarity = SequenceMatcher(
            None,
            current_text.lower(),
            previous_text.lower()
        ).ratio() * 100

        if similarity < 70:
            continue

        previous_fields = extract_important_document_fields(previous_text)

        previous_name = normalize(
            previous_fields.get("Person Name", "")
        )
        previous_reference = normalize(
            previous_fields.get("Reference Number", "")
        )

        same_person = bool(
            current_name and previous_name
            and current_name == previous_name
        )

        same_reference = bool(
            current_reference and previous_reference
            and current_reference == previous_reference
        )

        # Same template alone is not enough for identity comparison.
        if not same_person and not same_reference:
            ignored_matches.append({
                "document_id": document.get("id"),
                "filename": document.get("filename"),
                "text_similarity": round(similarity, 2),
                "reason": (
                    "Similar document content, but person name and "
                    "reference number do not match."
                )
            })
            continue

        changes = []

        for field, new_value in current_fields.items():
            old_value = previous_fields.get(field)

            if not old_value or not new_value:
                continue

            if normalize(old_value) != normalize(new_value):
                changes.append({
                    "field": field,
                    "previous_value": old_value,
                    "current_value": new_value,
                    "change_type": "Changed"
                })

        if changes:
            results.append({
                "document_id": document.get("id"),
                "filename": document.get("filename"),
                "text_similarity": round(similarity, 2),
                "identity_match": (
                    "Same Person and Reference"
                    if same_person and same_reference
                    else "Same Person"
                    if same_person
                    else "Same Reference Number"
                ),
                "changed_fields_count": len(changes),
                "changes": changes
            })

    results.sort(
        key=lambda item: item["changed_fields_count"],
        reverse=True
    )

    return {
        "status": (
            "Important Changes Found"
            if results else
            "Similar Templates Only"
            if ignored_matches else
            "No Important Changes Found"
        ),
        "current_fields": current_fields,
        "matches": results,
        "template_matches_ignored": ignored_matches,
        "message": (
            "Important fields are compared only when the person name "
            "or reference number provides an identity match. "
            "Similar templates alone are not treated as identity matches."
        )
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

TRAINING_DATA = [
    ("internship offer letter joining date company position", "Offer Letter"),
    ("job offer employment salary appointment letter", "Offer Letter"),
    ("congratulations selected internship offer", "Offer Letter"),
    ("certificate successfully completed course", "Certificate"),
    ("this is to certify awarded completion training", "Certificate"),
    ("participation certificate achievement", "Certificate"),
    ("university marksheet semester examination grades", "Marksheet"),
    ("statement of marks subject grades result", "Marksheet"),
    ("academic transcript semester percentage", "Marksheet"),
    ("aadhaar identity proof date of birth address", "Identity Proof"),
    ("government identity card identification number", "Identity Proof"),
    ("proof of identity name address photograph", "Identity Proof"),
    ("invoice payment receipt bill amount", "Other"),
    ("application form details submitted", "Other"),
    ("document reference information details", "Other"),
]

_model_vectorizer = TfidfVectorizer(ngram_range=(1, 2))
_model_classifier = LogisticRegression(max_iter=1000)

_X = [item[0] for item in TRAINING_DATA]
_y = [item[1] for item in TRAINING_DATA]

_model_classifier.fit(_model_vectorizer.fit_transform(_X), _y)


def detect_document_type(extracted_text):
    if not extracted_text or len(extracted_text.strip()) < 10:
        return "Unknown"

    features = _model_vectorizer.transform([extracted_text.lower()])
    probabilities = _model_classifier.predict_proba(features)[0]
    best_index = probabilities.argmax()

    return _model_classifier.classes_[best_index]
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


def analyze_document_risk(
    quality_result: dict,
    expiry_result: dict,
    visual_analysis=None,
    qr_result=None,
    important_field_analysis=None,
    tamper_result=None
) -> dict:
    """Calculate explainable risk indicators without claiming authenticity."""
    risk_score = 0
    risk_factors = []
    review_reasons = []
    changed_fields = []

    # 1. Document quality
    quality = quality_result.get("quality", "Unknown")
    if quality == "Poor":
        risk_score += 20
        risk_factors.append("Poor document quality detected (+20)")
    elif quality == "Medium":
        risk_score += 10
        risk_factors.append("Medium document quality detected (+10)")

    # 2. Expiry analysis
    expiry_status = expiry_result.get("status", "Unknown")
    if expiry_status == "Expired":
        risk_score += 50
        risk_factors.append("Document has expired (+50)")
    elif expiry_status == "Expiry Date Not Found":
        review_reasons.append(
            "Expiry date could not be identified; validity is undetermined."
        )

    # 3. Visual similarity is informational, not direct risk.
    visual_matches = (
        visual_analysis.get("matches", []) if visual_analysis else []
    )
    highest_similarity = max(
        (match.get("similarity", 0) for match in visual_matches),
        default=0
    )
    if highest_similarity >= 90:
        review_reasons.append(
            f"Similar document layout/content found ({highest_similarity:.2f}%). "
            "This is not proof of fraud."
        )

    # 4. Identity-linked important field changes
    field_weights = {
        "Person Name": 30,
        "Reference Number": 25,
        "Expiry Date": 20,
        "Issue Date": 15,
        "Internship Duration": 15,
        "Email": 10,
        "Phone Number": 10,
        "Percentage / Marks": 10,
        "Salary / Stipend": 10
    }
    detected_fields = {}
    if important_field_analysis:
        for match in important_field_analysis.get("matches", []):
            for change in match.get("changes", []):
                field = change.get("field")
                if field not in field_weights:
                    continue
                if field not in detected_fields:
                    detected_fields[field] = {
                        "field": field,
                        "previous_value": change.get("previous_value"),
                        "current_value": change.get("current_value"),
                        "previous_document": match.get("filename"),
                        "weight": field_weights[field]
                    }

    for field, details in detected_fields.items():
        risk_score += details["weight"]
        changed_fields.append(details)
        risk_factors.append(
            f"Identity-linked field changed: {field} (+{details['weight']} points)"
        )

    if changed_fields:
        review_reasons.append(
            "Important field differences were found in documents "
            "with a matching identity anchor."
        )

    # 5. Tampering screening is surfaced as a review indicator only.
    # Its heuristic scores are not calibrated probabilities and add no points.
    tamper_status = "Not Available"
    tamper_method = None
    tamper_findings = []
    if tamper_result:
        tamper_status = tamper_result.get("status", "Unknown")
        tamper_method = tamper_result.get("method")
        tamper_findings = tamper_result.get("findings", [])
        if tamper_status == "Screening Completed":
            if tamper_method == "PDF Structural Screening" and (
                (tamper_result.get("score") or 0) > 0
            ):
                review_reasons.append(
                    "PDF structural screening found unusual font-size "
                    "patterns. Manual review is recommended; this is not "
                    "proof of tampering."
                )
            elif tamper_method == "Error Level Analysis (ELA)":
                review_reasons.append(
                    "JPEG ELA screening completed. Its measured difference "
                    "is not a calibrated fraud score and needs contextual review."
                )
        elif tamper_status == "Analysis Failed":
            review_reasons.append(
                "Tampering screening could not be completed."
            )

    # 6. QR detection does not establish issuer authenticity.
    if qr_result and qr_result.get("qr_found"):
        review_reasons.append(
            "QR code detected, but issuer authenticity was not independently verified."
        )

    risk_score = min(risk_score, 100)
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
        "review_reasons": review_reasons,
        "changed_fields": changed_fields,
        "visual_similarity": round(highest_similarity, 2),
        "tamper_screening": {
            "status": tamper_status,
            "method": tamper_method,
            "findings": tamper_findings
        },
        "risk_explanation": (
            "Risk points are based on document quality, expiry and "
            "identity-linked field changes. Visual and tampering screening "
            "are review indicators only, not proof of fraud or authenticity."
        )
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
    visual_analysis=None,
    qr_result=None,
    extracted_text="",
    important_field_analysis=None,
    tamper_result=None
):
    """Build a transparent verification report; never assert unverified authenticity."""
    issues = []
    information = []

    # 1. Quality
    if quality_result.get("quality") == "Poor":
        issues.append("Poor document quality detected")
    elif quality_result.get("quality") == "Medium":
        information.append("Document readability needs attention")

    # 2. Expiry
    if expiry_result.get("status") == "Expired":
        issues.append("Document has expired")
    elif expiry_result.get("status") == "Expiry Date Not Found":
        information.append(
            "Expiry date could not be identified; validity is undetermined"
        )

    # 3. Name extraction
    if name_match_result.get("status") == "Name Not Found":
        information.append("Person name could not be extracted")

    # 4. Visual similarity
    visual_matches = visual_analysis.get("matches", []) if visual_analysis else []
    if visual_matches:
        highest_similarity = max(
            (match.get("similarity", 0) for match in visual_matches),
            default=0
        )
        information.append(
            f"Similar document layout/content found ({highest_similarity:.2f}%). "
            "Similarity alone does not establish document tampering."
        )

    # 5. Identity-linked field changes
    if important_field_analysis:
        field_matches = important_field_analysis.get("matches", [])
        if field_matches:
            issues.append(
                "Important field differences found in documents "
                "with a matching identity anchor"
            )
        ignored = important_field_analysis.get("template_matches_ignored", [])
        if ignored:
            information.append(
                f"{len(ignored)} similar document template(s) were excluded "
                "from identity comparison because the person name and "
                "reference number did not match."
            )

    # 6. Tampering screening: report observations without treating them as proof.
    if tamper_result:
        tamper_status = tamper_result.get("status", "Unknown")
        tamper_method = tamper_result.get("method", "Unknown method")
        if tamper_status == "Screening Completed":
            information.append(
                f"Tampering screening completed using {tamper_method}. "
                "Its indicators require contextual/manual review and do not "
                "prove tampering or authenticity."
            )
            for finding in tamper_result.get("findings", [])[:5]:
                information.append(f"Tampering screening finding: {finding}")
        elif tamper_status == "Analysis Failed":
            information.append(
                "Tampering screening could not be completed; no conclusion "
                "can be drawn from this check."
            )
        else:
            information.append(
                "Tampering screening is unavailable for this file format."
            )

    # 7. QR analysis
    qr_status = "QR Code Not Found"
    if qr_result and qr_result.get("qr_found"):
        qr_status = "QR Decoded — Issuer Not Verified"
        document_text = extracted_text or ""
        for qr in qr_result.get("qr_codes", []):
            qr_data = qr.get("data", "")
            if not qr_data:
                continue
            qr_ids = re.findall(r"\d{6,}", qr_data)
            document_ids = re.findall(r"\d{6,}", document_text)
            if any(
                qr_id == document_id or document_id.endswith(qr_id)
                for qr_id in qr_ids
                for document_id in document_ids
            ):
                qr_status = "QR Reference ID Matches"
                break

        if qr_status == "QR Decoded — Issuer Not Verified":
            information.append(
                "QR code was decoded, but issuer authenticity was not independently verified"
            )
        else:
            information.append(
                "QR reference identifier matches information extracted from the document"
            )
    else:
        information.append("No QR code was detected")

    status = "Needs Review" if issues else "Verification Pending"
    return {
        "verification_status": status,
        "verification_issues": issues,
        "additional_information": information,
        "qr_verification_status": qr_status,
        "issuer_verification": "Not Independently Verified",
        "authenticity_confirmed": False
    }

