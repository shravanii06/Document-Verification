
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
            # Users table must exist before adding document ownership.
            connection.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'User',
                    created_at TEXT NOT NULL
                )
            """)

            connection.execute("""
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
            """)

            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(documents)"
                ).fetchall()
            }

            migrations = {
                "user_id": "INTEGER REFERENCES users(id)",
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
                "tamper_analysis": "TEXT",
            }

            for column_name, column_type in migrations.items():
                if column_name not in columns:
                    connection.execute(
                        f"ALTER TABLE documents ADD COLUMN {column_name} {column_type}"
                    )

            admin = connection.execute(
                "SELECT id FROM users WHERE role = 'Admin' ORDER BY id LIMIT 1"
            ).fetchone()

            if admin:
                connection.execute(
                    "UPDATE documents SET user_id = ? WHERE user_id IS NULL",
                    (admin["id"],)
                )

            connection.execute("""
                CREATE TABLE IF NOT EXISTS document_matches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL,
                    matched_document_id INTEGER NOT NULL,
                    match_type TEXT NOT NULL,
                    similarity REAL NOT NULL,
                    details TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE (document_id, matched_document_id, match_type)
                )
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_document_matches_document
                ON document_matches(document_id)
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_documents_user
                ON documents(user_id)
            """)


def find_by_hash(file_hash: str, user_id: int):
    with closing(get_connection()) as connection:
        row = connection.execute(
            "SELECT id FROM documents WHERE file_hash = ? AND user_id = ?",
            (file_hash, user_id),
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
    user_id: int,
    document_type: Optional[str] = None,
    verification_status: Optional[str] = None,
    qr_code_data: Optional[str] = None,
    qr_verification_status: Optional[str] = None,
    tamper_analysis: Optional[str] = None
) -> int:
    with closing(get_connection()) as connection:
        with connection:
            cursor = connection.execute("""
                INSERT INTO documents (
                    filename, stored_filename, file_type, file_size,
                    file_hash, upload_date, status, extracted_text,
                    quality, blur_score, brightness, quality_issues,
                    person_name, user_id, document_type, verification_status,
                    qr_code_data, qr_verification_status, tamper_analysis
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                filename, stored_filename, file_type, file_size,
                file_hash, upload_date, status, extracted_text,
                quality, blur_score, brightness, quality_issues,
                person_name, user_id, document_type, verification_status,
                qr_code_data, qr_verification_status, tamper_analysis
            ))
            return cursor.lastrowid


def list_documents(user_id: Optional[int] = None) -> List[Dict[str, object]]:
    with closing(get_connection()) as connection:
        if user_id is None:
            rows = connection.execute(
                "SELECT * FROM documents ORDER BY id DESC"
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM documents WHERE user_id = ? ORDER BY id DESC",
                (user_id,)
            ).fetchall()

    return [dict(row) for row in rows]
def get_document(
    document_id: int, user_id: Optional[int] = None
) -> Optional[Dict[str, object]]:
    with closing(get_connection()) as connection:
        if user_id is None:
            row = connection.execute(
                "SELECT * FROM documents WHERE id = ?",
                (document_id,)
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT * FROM documents WHERE id = ? AND user_id = ?",
                (document_id, user_id)
            ).fetchone()

    return dict(row) if row else None

def delete_document(
    document_id: int, user_id: Optional[int] = None
) -> Optional[str]:
    with closing(get_connection()) as connection:
        with connection:
            if user_id is None:
                row = connection.execute(
                    "SELECT stored_filename FROM documents WHERE id = ?",
                    (document_id,)
                ).fetchone()
            else:
                row = connection.execute(
                    """
                    SELECT stored_filename FROM documents
                    WHERE id = ? AND user_id = ?
                    """,
                    (document_id, user_id)
                ).fetchone()

            if row is None:
                return None

            connection.execute(
                """
                DELETE FROM document_matches
                WHERE document_id = ? OR matched_document_id = ?
                """,
                (document_id, document_id)
            )

            connection.execute(
                "DELETE FROM documents WHERE id = ?",
                (document_id,)
            )

    return row["stored_filename"]

def save_perceptual_hashes(document_id: int, hashes: str) -> None:
    with closing(get_connection()) as connection:
        with connection:
            connection.execute(
                "UPDATE documents SET perceptual_hashes = ? WHERE id = ?",
                (hashes, document_id),
            )


def get_documents_for_matching(
    exclude_id: Optional[int] = None,
    user_id: Optional[int] = None
):
    query = """
        SELECT id, filename, stored_filename, file_type,
               perceptual_hashes, extracted_text
        FROM documents
        WHERE 1 = 1
    """
    params = []

    if user_id is not None:
        query += " AND user_id = ?"
        params.append(user_id)

    if exclude_id is not None:
        query += " AND id != ?"
        params.append(exclude_id)

    query += " ORDER BY id DESC"

    with closing(get_connection()) as connection:
        rows = connection.execute(query, params).fetchall()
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
            connection.execute("""
                INSERT OR REPLACE INTO document_matches (
                    document_id, matched_document_id, match_type,
                    similarity, details, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                document_id, matched_document_id, match_type,
                similarity, details,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            ))


def update_verification_status(document_id, verification_status):
    with closing(get_connection()) as connection:
        with connection:
            cursor = connection.execute("""
                UPDATE documents SET verification_status = ? WHERE id = ?
            """, (verification_status, document_id))
            return cursor.rowcount > 0
