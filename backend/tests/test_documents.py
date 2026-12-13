
import pytest
from io import BytesIO
from PIL import Image

from app.services.documents import analyze_tampering_indicators

from app.services.documents import detect_document_type


def test_offer_letter():
    assert detect_document_type(
        "Internship offer letter joining date company position"
    ) == "Offer Letter"


def test_job_offer():
    assert detect_document_type(
        "Job offer employment salary appointment letter"
    ) == "Offer Letter"


def test_internship_offer():
    assert detect_document_type(
        "Congratulations selected internship offer"
    ) == "Offer Letter"


def test_certificate():
    assert detect_document_type(
        "Certificate successfully completed course"
    ) == "Certificate"


def test_training_certificate():
    assert detect_document_type(
        "This is to certify awarded completion training"
    ) == "Certificate"


def test_marksheet():
    assert detect_document_type(
        "University marksheet semester examination grades"
    ) == "Marksheet"


def test_academic_transcript():
    assert detect_document_type(
        "Academic transcript semester percentage"
    ) == "Marksheet"


def test_identity_proof():
    assert detect_document_type(
        "Aadhaar identity proof date of birth address"
    ) == "Identity Proof"


def test_empty_text():
    assert detect_document_type("") == "Unknown"


def test_short_text():
    assert detect_document_type("hello") == "Unknown"

def test_tampering_screening_for_jpeg():
    image = Image.new("RGB", (200, 200), "white")

    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=95)

    result = analyze_tampering_indicators(
        buffer.getvalue(),
        ".jpg"
    )

    assert result["status"] == "Screening Completed"
    assert result["method"] == "Error Level Analysis (ELA)"
    assert result["mean_difference"] is not None
    assert result["max_difference"] is not None

def test_tampering_screening_for_pdf():
    import fitz

    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Document verification test")

    content = pdf.tobytes()
    pdf.close()

    result = analyze_tampering_indicators(content, ".pdf")

    assert result["status"] == "Screening Completed"
    assert result["method"] == "PDF Structural Screening"
    assert result["page_details"][0]["page"] == 1
    assert "limitations" in result


def test_tampering_screening_for_invalid_pdf():
    result = analyze_tampering_indicators(
        b"sample pdf content",
        ".pdf"
    )

    assert result["status"] == "Analysis Failed"
