"""Seed satu pengguna administrator awal secara aman dan idempotent."""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.database.models.enums import UserRole
from app.database.models.user import User
from app.database.session import get_engine


class SeedAdminConflictError(RuntimeError):
    """Email seed sudah digunakan oleh pengguna non-admin."""


@dataclass(frozen=True)
class SeedAdminResult:
    user: User
    created: bool


def seed_admin(
    db: Session,
    *,
    name: str,
    email: str,
    password: str,
) -> SeedAdminResult:
    """Buat admin jika belum ada tanpa mengubah akun yang sudah tersedia."""
    normalized_name = name.strip()
    normalized_email = email.strip().lower()

    if not normalized_name:
        raise ValueError("Nama admin tidak boleh kosong.")
    if not normalized_email:
        raise ValueError("Email admin tidak boleh kosong.")
    if not 8 <= len(password) <= 128:
        raise ValueError("Password admin harus sepanjang 8-128 karakter.")

    existing_user = db.scalar(
        select(User).where(func.lower(User.email) == normalized_email)
    )
    if existing_user is not None:
        if existing_user.role != UserRole.ADMIN:
            raise SeedAdminConflictError(
                "Email seed sudah digunakan oleh pengguna yang bukan ADMIN."
            )
        return SeedAdminResult(user=existing_user, created=False)

    admin = User(
        nama=normalized_name,
        email=normalized_email,
        password_hash=hash_password(password),
        role=UserRole.ADMIN,
        status=True,
    )

    try:
        db.add(admin)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return SeedAdminResult(user=admin, created=True)


def main() -> int:
    settings = get_settings()
    with Session(get_engine(), autoflush=False, expire_on_commit=False) as db:
        try:
            result = seed_admin(
                db,
                name=settings.seed_admin_name,
                email=str(settings.seed_admin_email),
                password=settings.seed_admin_password.get_secret_value(),
            )
        except SeedAdminConflictError as exc:
            print(f"Seed admin gagal: {exc}")
            return 1

    if result.created:
        print(f"Admin berhasil dibuat: {result.user.email}")
    else:
        print(f"Admin sudah tersedia: {result.user.email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
