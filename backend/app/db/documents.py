import sqlite3
from datetime import datetime
from contextlib import closing
from typing import Dict, List, Optional

from app.config import DATABASE_PATH


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    return connection



def initialize_database() -> None:
    with closing(get_connection()) as connection:
        with connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT NOT NULL,
                    stored_filename TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    file_hash TEXT NOT NULL,
                    upload_date TEXT NOT NULL,
                    status TEXT NOT NULL
                )
                """
            )

            columns = [
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(documents)"
                ).fetchall()
            ]

            migrations = {
                "manual_review_status": "TEXT DEFAULT 'Pending'",
                "extracted_text": "TEXT",
                "quality": "TEXT",
                "document_type": "TEXT",
                "person_name": "TEXT",
                "verification_status": "TEXT",
                "blur_score": "REAL",
                "brightness": "REAL",
                "quality_issues": "TEXT",
                "perceptual_hashes": "TEXT",
                "qr_code_data": "TEXT",
                "qr_verification_status": "TEXT",
            }

            for column_name, column_type in migrations.items():
                if column_name not in columns:
                    connection.execute(
                        f"ALTER TABLE documents ADD COLUMN {column_name} {column_type}"
                    )

            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS document_matches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL,
                    matched_document_id INTEGER NOT NULL,
                    match_type TEXT NOT NULL,
                    similarity REAL NOT NULL,
                    details TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE (
                        document_id,
                        matched_document_id,
                        match_type
                    )
                )
                """
            )

            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_document_matches_document
                ON document_matches(document_id)
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'User',
                    created_at TEXT NOT NULL
                )
                """
            )

def find_by_hash(file_hash: str) -> Optional[Dict[str, object]]:
    with closing(get_connection()) as connection:
        row = connection.execute(
            "SELECT id FROM documents WHERE file_hash = ?",
            (file_hash,),
        ).fetchone()

    return dict(row) if row else None



def create_document(
    filename: str,
    stored_filename: str,
    file_type: str,
    file_size: int,
    file_hash: str,
    upload_date: str,
    status: str,
    extracted_text: str,
    quality: str,
    blur_score: float,
    brightness: float,
    quality_issues: str,
    person_name: Optional[str],
    document_type: Optional[str] = None,
    verification_status: Optional[str] = None,
    qr_code_data: Optional[str] = None,
    qr_verification_status: Optional[str] = None
) -> int:
    with closing(get_connection()) as connection:
        with connection:
            cursor = connection.execute(
                """
                INSERT INTO documents
                    (
                        filename, stored_filename, file_type, file_size,
                        file_hash, upload_date, status, extracted_text,
                        quality, blur_score, brightness, quality_issues,
                        person_name, document_type, verification_status,
                        qr_code_data, qr_verification_status
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    filename, stored_filename, file_type, file_size,
                    file_hash, upload_date, status, extracted_text,
                    quality, blur_score, brightness, quality_issues,
                    person_name, document_type, verification_status,
                    qr_code_data, qr_verification_status
                ),
            )

            return cursor.lastrowid

def list_documents() -> List[Dict[str, object]]:
    with closing(get_connection()) as connection:
        rows = connection.execute(
            """
            SELECT id, filename, stored_filename, file_type, file_size, upload_date,
                   status, extracted_text, quality, blur_score,
                   brightness, quality_issues, person_name, document_type,
                   verification_status, manual_review_status,qr_code_data, qr_verification_status
            FROM documents
            ORDER BY id DESC
            """
        ).fetchall()

    return [dict(row) for row in rows]


def get_document(document_id: int) -> Optional[Dict[str, object]]:
    with closing(get_connection()) as connection:
        row = connection.execute(
            """
            SELECT id, filename, stored_filename, file_type, file_size, upload_date,
                   status, extracted_text, quality, blur_score,
                   brightness, quality_issues, person_name, document_type,
                   verification_status, manual_review_status,qr_code_data, qr_verification_status
            FROM documents
            WHERE id = ?
            """,
            (document_id,),
        ).fetchone()

    return dict(row) if row else None


def update_manual_review(
    document_id: int,
    decision: str
) -> bool:
    if decision not in ("Approved", "Rejected"):
        raise ValueError("Decision must be Approved or Rejected")

    with closing(get_connection()) as connection:
        with connection:
            cursor = connection.execute(
                """
                UPDATE documents
                SET manual_review_status = ?
                WHERE id = ?
                """,
                (decision, document_id),
            )

            return cursor.rowcount > 0


def delete_document(document_id: int) -> Optional[str]:
    with closing(get_connection()) as connection:
        with connection:
            row = connection.execute(
                "SELECT stored_filename FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()

            if not row:
                return None

            connection.execute(
                "DELETE FROM documents WHERE id = ?",
                (document_id,),
            )

    return str(row["stored_filename"])


def save_perceptual_hashes(document_id: int, hashes: str) -> None:
    with closing(get_connection()) as connection:
        with connection:
            connection.execute(
                """
                UPDATE documents
                SET perceptual_hashes = ?
                WHERE id = ?
                """,
                (hashes, document_id),
            )



def get_documents_for_matching(exclude_id: Optional[int] = None):
    with closing(get_connection()) as connection:
        if exclude_id is None:
            rows = connection.execute(
                """
                SELECT id, filename, stored_filename, file_type,
                       perceptual_hashes, extracted_text
                FROM documents
                ORDER BY id DESC
                """
            ).fetchall()
        else:
            rows = connection.execute(
                """
                SELECT id, filename, stored_filename, file_type,
                       perceptual_hashes, extracted_text
                FROM documents
                WHERE id != ?
                ORDER BY id DESC
                """,
                (exclude_id,),
            ).fetchall()

    return [dict(row) for row in rows]

def save_document_match(
    document_id: int,
    matched_document_id: int,
    match_type: str,
    similarity: float,
    details: Optional[str] = None
) -> None:
    with closing(get_connection()) as connection:
        with connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO document_matches
                (
                    document_id,
                    matched_document_id,
                    match_type,
                    similarity,
                    details,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    document_id,
                    matched_document_id,
                    match_type,
                    similarity,
                    details,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                ),
            )


def update_verification_status(document_id, verification_status):
    with closing(get_connection()) as connection:
        with connection:
            cursor = connection.execute(
                """
                UPDATE documents
                SET verification_status = ?
                WHERE id = ?
                """,
                (verification_status, document_id)
            )

            return cursor.rowcount > 0

