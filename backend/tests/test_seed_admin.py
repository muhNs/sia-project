import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.security import verify_password
from app.database.models.enums import UserRole
from app.database.models.user import User
from app.database.seed_admin import SeedAdminConflictError, seed_admin


class SeedAdminTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        with self.engine.begin() as connection:
            connection.exec_driver_sql(
                """
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nama VARCHAR(100) NOT NULL,
                    email VARCHAR(150) NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    role VARCHAR(20) NOT NULL,
                    status BOOLEAN NOT NULL,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def tearDown(self) -> None:
        self.engine.dispose()

    def test_seed_is_idempotent_and_does_not_reset_password(self) -> None:
        with Session(self.engine, expire_on_commit=False) as db:
            first = seed_admin(
                db,
                name=" Administrator ",
                email=" ADMIN@EXAMPLE.COM ",
                password="Admin123!",
            )
            original_hash = first.user.password_hash
            second = seed_admin(
                db,
                name="Nama Baru",
                email="admin@example.com",
                password="Different123!",
            )

        self.assertTrue(first.created)
        self.assertFalse(second.created)
        self.assertEqual(first.user.email, "admin@example.com")
        self.assertEqual(first.user.nama, "Administrator")
        self.assertEqual(first.user.role, UserRole.ADMIN)
        self.assertTrue(first.user.status)
        self.assertTrue(verify_password("Admin123!", original_hash))
        self.assertEqual(second.user.password_hash, original_hash)

    def test_seed_rejects_existing_non_admin_email(self) -> None:
        with Session(self.engine, expire_on_commit=False) as db:
            db.add(
                User(
                    nama="Accountant",
                    email="admin@example.com",
                    password_hash="existing-hash",
                    role=UserRole.ACCOUNTANT,
                    status=True,
                )
            )
            db.commit()

            with self.assertRaises(SeedAdminConflictError):
                seed_admin(
                    db,
                    name="Administrator",
                    email="admin@example.com",
                    password="Admin123!",
                )


if __name__ == "__main__":
    unittest.main()
