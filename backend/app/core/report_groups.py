"""Canonical report groups for CoA, financial statements and dashboard filters."""

from typing import Literal

from app.database.models.enums import AccountCategory, ReportGroup


REPORT_GROUPS = {
    AccountCategory.ASSET: {
        ReportGroup.ASET_LANCAR: "Aset Lancar",
        ReportGroup.ASET_TIDAK_LANCAR: "Aset Tidak Lancar",
    },
    AccountCategory.LIABILITY: {
        ReportGroup.LIABILITAS_JANGKA_PENDEK: "Liabilitas Jangka Pendek",
        ReportGroup.LIABILITAS_JANGKA_PANJANG: "Liabilitas Jangka Panjang",
    },
    AccountCategory.EQUITY: {
        ReportGroup.MODAL: "Modal",
        ReportGroup.SALDO_LABA: "Saldo Laba",
        ReportGroup.EKUITAS_LAIN: "Ekuitas Lain",
    },
    AccountCategory.REVENUE: {
        ReportGroup.PENJUALAN_BERSIH: "Penjualan Bersih",
        ReportGroup.PENGHASILAN_OPERASIONAL_LAIN: "Penghasilan Operasional Lain",
        ReportGroup.PENGHASILAN_LAIN: "Penghasilan Lain",
    },
    AccountCategory.EXPENSE: {
        ReportGroup.HPP: "HPP / COGS",
        ReportGroup.BEBAN_OPERASIONAL: "Beban Operasional",
        ReportGroup.BEBAN_KEUANGAN: "Beban Keuangan",
        ReportGroup.BEBAN_LAIN: "Beban Lain",
        ReportGroup.BEBAN_PAJAK_PENGHASILAN: "Beban Pajak Penghasilan",
    },
}

ReportGroupValue = ReportGroup | Literal["BELUM_DIPETAKAN"]
UNMAPPED = "BELUM_DIPETAKAN"
REPORT_GROUP_ORDER = {group: index for index, group in enumerate((
    *REPORT_GROUPS[AccountCategory.ASSET],
    *REPORT_GROUPS[AccountCategory.LIABILITY],
    *REPORT_GROUPS[AccountCategory.EQUITY],
    ReportGroup.PENJUALAN_BERSIH,
    ReportGroup.HPP,
    ReportGroup.PENGHASILAN_OPERASIONAL_LAIN,
    ReportGroup.BEBAN_OPERASIONAL,
    ReportGroup.PENGHASILAN_LAIN,
    ReportGroup.BEBAN_KEUANGAN,
    ReportGroup.BEBAN_LAIN,
    ReportGroup.BEBAN_PAJAK_PENGHASILAN,
    UNMAPPED,
))}


def validate_report_group(category: AccountCategory, value: str) -> ReportGroup:
    if value not in REPORT_GROUPS[category]:
        raise ValueError("Report Group tidak sesuai dengan kategori akun.")
    return ReportGroup(value)


def stored_report_group(category: AccountCategory, value: str | None) -> ReportGroupValue:
    return UNMAPPED if value is None else validate_report_group(category, value)


def parse_report_group_label(category: AccountCategory, value: str) -> ReportGroup:
    def key(text: str) -> str:
        return " ".join(text.replace("_", " ").replace("/", " / ").casefold().split())

    label_key = key(value)
    for group, label in REPORT_GROUPS[category].items():
        if label_key in (key(group.value), key(label)):
            return group
    if category == AccountCategory.EXPENSE and label_key in {
        "cogs", "harga pokok penjualan", "beban pokok penjualan",
    }:
        return ReportGroup.HPP
    raise ValueError("Gunakan kode atau label Report Group yang sesuai dengan kategori akun.")


REPORT_GROUP_CHECK = "report_group IS NULL OR (LENGTH(report_group) = LENGTH(TRIM(report_group)) AND (" + " OR ".join(
    f"(kategori_akun = '{category.value}' AND report_group IN "
    f"({', '.join(repr(group.value) for group in groups)}))"
    for category, groups in REPORT_GROUPS.items()
) + "))"
