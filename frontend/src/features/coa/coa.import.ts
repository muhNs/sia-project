import axios from 'axios';
import { getApiErrorMessage } from '@/lib/http';
import type { AccountImportIssue } from './types/coa.types';

export function validateAccountImportFile(file: File | null): string {
  if (!file) return 'Pilih satu file CSV atau Excel (.xlsx) terlebih dahulu.';
  if (!/\.(csv|xlsx)$/i.test(file.name)) return 'Format file tidak didukung. Pilih file .csv atau .xlsx.';
  return '';
}

export function getAccountImportIssues(error: unknown): AccountImportIssue[] {
  if (axios.isAxiosError<{ detail?: unknown }>(error)) {
    const detail = error.response?.data?.detail;
    if (Array.isArray(detail)) {
      const issues: AccountImportIssue[] = [];
      for (const item of detail) {
        if (!item || typeof item !== 'object') continue;
        if (typeof item.message === 'string') {
          issues.push({
            row: typeof item.row === 'number' ? item.row : null,
            field: typeof item.field === 'string' ? item.field : 'file',
            message: item.message,
          });
        } else if (typeof item.msg === 'string') {
          issues.push({
            row: null,
            field: Array.isArray(item.loc) ? item.loc.join('.') : 'file',
            message: item.msg,
          });
        }
      }
      if (issues.length) return issues;
    }
  }
  return [{ row: null, field: 'file', message: getApiErrorMessage(error, 'Gagal mengimpor akun. Silakan coba lagi.') }];
}
