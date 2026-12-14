from enum import StrEnum


class UserRole(StrEnum):
    ADMIN = "ADMIN"
    ACCOUNTANT = "ACCOUNTANT"


class AccountCategory(StrEnum):
    ASSET = "ASSET"
    LIABILITY = "LIABILITY"
    EQUITY = "EQUITY"
    REVENUE = "REVENUE"
    EXPENSE = "EXPENSE"


class NormalBalance(StrEnum):
    DEBIT = "DEBIT"
    CREDIT = "CREDIT"


class AccountStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class JournalType(StrEnum):
    GENERAL = "GENERAL"
    OPENING = "OPENING"


class JournalStatus(StrEnum):
    DRAFT = "DRAFT"
    POSTED = "POSTED"


class JournalSource(StrEnum):
    MANUAL = "MANUAL"
    AI_AGENT = "AI_AGENT"


class JournalNumberMode(StrEnum):
    AUTO = "AUTO"
    MANUAL = "MANUAL"
