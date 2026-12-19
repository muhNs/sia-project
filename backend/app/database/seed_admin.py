"""Seed satu pengguna administrator awal secara aman dan idempotent."""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password, validate_new_password
from app.database.models.enums import UserRole
from app.database.models.user import User
from app.database.session import get_engine


class SeedAdminConflictError(RuntimeError):
    """State akun yang ada tidak cocok dengan konfigurasi bootstrap."""


@dataclass(frozen=True)
class SeedAdminResult:
    user: User
    created: bool


def _existing_admin(db: Session, email: str) -> User | None:
    admins = db.scalars(
        select(User).where(User.role == UserRole.ADMIN).limit(2)
        .execution_options(populate_existing=True)
    ).all()
    if len(admins) > 1:
        raise SeedAdminConflictError(
            "Ditemukan lebih dari satu ADMIN. Pemilik sistem harus menyelesaikan konflik akun."
        )
    if admins:
        admin = admins[0]
        if not admin.status:
            raise SeedAdminConflictError(
                "ADMIN yang tersedia nonaktif. Pemilik sistem harus memulihkan akun."
            )
        if admin.email.lower() != email:
            raise SeedAdminConflictError("ADMIN sudah tersedia dengan email yang berbeda.")
        return admin
    if db.scalar(select(User.id).where(func.lower(User.email) == email).limit(1)) is not None:
        raise SeedAdminConflictError("Email seed sudah digunakan oleh pengguna yang bukan ADMIN.")
    return None


def seed_admin(
    db: Session,
    *,
    name: str,
    email: str,
    password: str,
) -> SeedAdminResult:
    """Buat admin jika belum ada tanpa mengubah akun yang sudah tersedia."""
    normalized_email = email.strip().lower()
    if not normalized_email:
        raise ValueError("Email admin tidak boleh kosong.")
    existing = _existing_admin(db, normalized_email)
    if existing is not None:
        return SeedAdminResult(user=existing, created=False)

    normalized_name = name.strip()
    if not normalized_name:
        raise ValueError("Nama admin tidak boleh kosong.")
    validate_new_password(password)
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
    except IntegrityError:
        # A concurrent seed (or accountant creation) may own the unique value now.
        db.rollback()
        existing = _existing_admin(db, normalized_email)
        if existing is not None:
            return SeedAdminResult(user=existing, created=False)
        raise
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
        except (SeedAdminConflictError, ValueError) as exc:
            print(f"Seed admin gagal: {exc}")
            return 1

    if result.created:
        print(f"Admin berhasil dibuat: {result.user.email}")
    else:
        print(f"Admin sudah tersedia: {result.user.email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
