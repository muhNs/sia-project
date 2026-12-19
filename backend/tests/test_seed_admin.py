import unittest

from sqlalchemy import create_engine, func, select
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
                    branch_id INTEGER,
                    status BOOLEAN NOT NULL,
                    admin_marker INTEGER GENERATED ALWAYS AS (CASE WHEN role = 'ADMIN' THEN 1 END) STORED,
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
                password="Admin test passphrase 72",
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
        self.assertTrue(verify_password("Admin test passphrase 72", original_hash))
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

    def test_new_admin_requires_explicit_strong_password(self) -> None:
        with Session(self.engine) as db:
            for password in ("", " " * 20, "passwordpassword"):
                with self.subTest(password=password), self.assertRaises(ValueError):
                    seed_admin(db, name="Administrator", email="admin@example.com", password=password)
            self.assertEqual(db.scalar(select(func.count()).select_from(User)), 0)

    def test_seed_rejects_different_admin_email(self) -> None:
        with Session(self.engine, expire_on_commit=False) as db:
            first = seed_admin(
                db, name="Administrator", email="admin@example.com", password="Admin test passphrase 72"
            )
            with self.assertRaisesRegex(SeedAdminConflictError, "email yang berbeda"):
                seed_admin(
                    db, name="Administrator", email="other@example.com", password="Another test passphrase"
                )
            self.assertEqual(db.scalars(select(User)).all(), [first.user])

    def test_seed_reports_invalid_existing_admin_state(self) -> None:
        with Session(self.engine) as db:
            db.add(User(
                nama="Existing Admin", email="admin@example.com",
                password_hash="existing-hash", role=UserRole.ADMIN, status=False,
            ))
            db.commit()
            with self.assertRaisesRegex(SeedAdminConflictError, "nonaktif"):
                seed_admin(db, name="Administrator", email="admin@example.com", password="")
            db.add(User(
                nama="Another Admin", email="other@example.com",
                password_hash="existing-hash", role=UserRole.ADMIN, status=True,
            ))
            db.commit()
            with self.assertRaisesRegex(SeedAdminConflictError, "lebih dari satu"):
                seed_admin(db, name="Administrator", email="admin@example.com", password="")
            self.assertEqual(db.scalar(select(func.count()).select_from(User)), 2)


if __name__ == "__main__":
    unittest.main()
