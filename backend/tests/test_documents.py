
import pytest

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
