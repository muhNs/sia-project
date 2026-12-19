export type ReferenceStatus = 'ACTIVE' | 'INACTIVE';
export type MappingField = 'journal_code' | 'description' | 'account_code' | 'debit' | 'credit' | 'transaction_date' | 'account_name';
export type ColumnMapping = Partial<Record<MappingField, number>>;

export interface ReferenceQuery {
  branchId?: number;
  search?: string;
  status?: ReferenceStatus | 'ALL';
  dateFrom?: string;
  dateTo?: string;
  page?: number;
  pageSize?: number;
}

export interface ReferenceMetadata {
  id: number;
  branchId: number;
  sourceJournalCode: string;
  transactionDate: string | null;
  sourceFilename: string;
  sourceSheet: string | null;
  status: ReferenceStatus;
  createdAt: string;
  updatedAt: string;
  createdBy: number;
  updatedBy: number | null;
  description?: string;
}

export interface ReferenceLine {
  accountId: number;
  accountCode: string;
  debit: string;
  credit: string;
}

export interface ReferenceDetail extends ReferenceMetadata {
  description: string;
  accountsValid: boolean;
  lines: Array<ReferenceLine & { currentAccountCode: string | null; currentAccountName: string | null; accountActive: boolean }>;
}

export interface ReferencePage {
  items: ReferenceMetadata[];
  total: number;
  page: number;
  pageSize: number;
}

export interface ImportOptions {
  sheet?: string | null;
  headerRow?: number | null;
  delimiter?: ',' | ';' | null;
  numberFormat?: 'auto' | 'id-ID' | 'en-US';
  dateFormat?: 'auto' | 'ISO' | 'DMY' | 'MDY';
  mapping?: ColumnMapping | null;
}

export interface ImportIssue {
  row: number | null;
  group: string | null;
  field: string;
  message: string;
}

export interface ImportPreview {
  filename: string;
  sheets: string[];
  options: ImportOptions;
  headers: string[];
  suggestedMapping: ColumnMapping;
  sampleRows: string[][];
  requiredFields: MappingField[];
  totalRows: number;
  totalGroups: number;
  valid: number;
  duplicates: number;
  inactiveDuplicates: number;
  conflicts: number;
  invalid: number;
  errors: ImportIssue[];
  warnings: ImportIssue[];
  fingerprint: string | null;
  examples: Array<{
    sourceJournalCode: string;
    transactionDate: string | null;
    description: string;
    lines: ReferenceLine[];
  }>;
}

export interface ReferenceImportResult {
  inserted: number;
  skipped: number;
  inactiveDuplicates: number;
}
