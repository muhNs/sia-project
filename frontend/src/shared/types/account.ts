export type AccountGroup = 'ASSET' | 'LIABILITY' | 'EQUITY' | 'REVENUE' | 'EXPENSE';
export type ReportGroup =
  | 'ASET_LANCAR' | 'ASET_TIDAK_LANCAR'
  | 'LIABILITAS_JANGKA_PENDEK' | 'LIABILITAS_JANGKA_PANJANG'
  | 'MODAL' | 'SALDO_LABA' | 'EKUITAS_LAIN'
  | 'PENJUALAN' | 'PENGHASILAN_OPERASIONAL_LAIN' | 'PENGHASILAN_LAIN'
  | 'HPP' | 'BEBAN_OPERASIONAL' | 'BEBAN_KEUANGAN' | 'BEBAN_LAIN' | 'BEBAN_PAJAK_PENGHASILAN';
export type ReportGroupValue = ReportGroup | 'BELUM_DIPETAKAN';
export type NormalBalance = 'DEBIT' | 'CREDIT';
export type AccountStatus = 'ACTIVE' | 'INACTIVE';
export interface Account {
  id: number; code: string; name: string; group: AccountGroup;
  normalBalance: NormalBalance; status: AccountStatus; createdAt: string; updatedAt: string;
}
