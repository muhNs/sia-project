// HTTP v1 contracts. Keep snake_case at the API boundary.
export interface ApiValidationIssue {
  transaction_id: string;
  message: string;
  line_index: number | null;
}

export interface ApiTransaction {
  transaction_id: string;
  sequence: number;
  description: string;
  transaction_date: string | null;
  status: 'PARSED' | 'CLASSIFIED' | 'NEEDS_CLARIFICATION' | 'NEEDS_CORRECTION' | 'VALID' | 'CANCELLED';
  lines: Array<{
    account_code: string;
    account_name: string | null;
    debit: string;
    credit: string;
  }>;
  total_debit: string | null;
  total_credit: string | null;
  questions: string[];
  issues: ApiValidationIssue[];
  edit_issues: ApiValidationIssue[];
  candidates: Record<string, Array<{ code: string; name: string; category: string }>>;
  facts: {
    kind: 'EQUIPMENT' | 'ELECTRICITY' | 'REVENUE' | 'UNKNOWN';
    transaction_date: string;
    amount: string | null;
    cash_amount: string | null;
    payment: 'CASH' | 'BANK' | 'PAYABLE' | null;
    bank_name: string | null;
  };
  reference_ids?: string[];
  llm_origins: Array<Record<string, string>>;
}

export interface ApiThreadSummary {
  thread_id: string;
  title: string;
  status: string;
  model_key: string | null;
  created_at: string;
  updated_at: string;
  proposal_version: number;
  can_approve: boolean;
}

export interface ApiSnapshot extends ApiThreadSummary {
  messages: Array<{ role: 'assistant' | 'user' | 'system'; content: string }>;
  transactions: ApiTransaction[];
  transaction_summary: {
    total: number;
    active: number;
    cancelled: number;
    valid: number;
    needs_clarification: number;
    needs_correction: number;
    total_debit: string;
    total_credit: string;
    ready: boolean;
  };
  affected_transaction_ids?: string[];
  saved_journals: Array<{
    transaction_id: string;
    journal_id: number;
    transaction_code: string;
  }>;
  domain_question: string | null;
  closure_reason: string | null;
  waiting_for: string | null;
  can_retry: boolean;
  model_usage: Array<Record<string, string>>;
}

export interface ApiTransactionSelectionAction {
  action: 'cancel_transaction' | 'restore_transaction';
  proposal_version: number;
  transaction_ids: string[];
}

export interface ApiThreadPage {
  items: ApiThreadSummary[];
  page: number;
  page_size: number;
  total: number;
}

export interface ApiModelCatalog {
  items: Array<{ model_key: string; label: string; kind: 'single' | 'combination' }>;
  default_model_key: string | null;
}

export interface ApiThreadModel {
  thread_id: string;
  model_key: string;
  updated_at: string;
}

export interface ApiAgentError {
  detail: string | Array<{ msg?: string; loc?: Array<string | number> }>;
  code?: string | null;
  thread_id?: string | null;
  issues?: ApiValidationIssue[];
  snapshot?: ApiSnapshot | null;
}
