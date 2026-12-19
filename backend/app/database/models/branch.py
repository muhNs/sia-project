from sqlalchemy import BigInteger, Boolean, Integer, JSON, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import MYSQL_TABLE_OPTIONS, Base, TimestampMixin


class Branch(TimestampMixin, Base):
    __tablename__ = "branches"
    __table_args__ = MYSQL_TABLE_OPTIONS

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(Text)
    status: Mapped[bool] = mapped_column(Boolean, server_default=text("1"))
    accounting_config: Mapped[dict[str, object] | None] = mapped_column(JSON(none_as_null=True))
