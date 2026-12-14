import type { DraftJournalInput } from '@/features/journals/types/journal.types';

export type AgentThreadStatus =
  | 'EMPTY'
  | 'PROCESSING'
  | 'NEEDS_CLARIFICATION'
  | 'READY_FOR_REVIEW'
  | 'EDITING'
  | 'NEEDS_CORRECTION'
  | 'SAVING'
  | 'DRAFT_SAVED'
  | 'CANCELLED'
  | 'FAILED';

export type AgentTransactionStatus =
  | 'NEEDS_CLARIFICATION'
  | 'READY_FOR_REVIEW'
  | 'NEEDS_CORRECTION'
  | 'DRAFT_SAVED';

export type AssistantRole = 'assistant' | 'user';

export interface AssistantMessage {
  id: string;
  role: AssistantRole;
  content: string;
  transactionId?: string;
  createdAt: string;
}

export interface AgentJournalLine {
  clientId: string;
  accountCode: string;
  accountName: string;
  debit: string;
  credit: string;
}

export interface AgentClarification {
  question: string;
  options: string[];
  answer?: string;
}

export interface AgentTransaction {
  transactionId: string;
  sequence: number;
  title: string;
  description: string;
  transactionDate: string;
  status: AgentTransactionStatus;
  lines: AgentJournalLine[];
  totalDebit: string | null;
  totalCredit: string | null;
  validationErrors: string[];
  clarification?: AgentClarification;
  sourceStatus?: string;
  candidates?: Record<string, Array<{ code: string; name: string; category: string }>>;
  llmOrigins?: Array<Record<string, string>>;
}

export interface SavedAgentJournal {
  transactionId: string;
  journalId: number;
  journalCode: string;
}

export interface AgentThreadSnapshot {
  threadId: string;
  title: string;
  status: AgentThreadStatus;
  updatedAt: string;
  proposalVersion: number;
  messages: AssistantMessage[];
  transactions: AgentTransaction[];
  canApprove: boolean;
  savedJournals: SavedAgentJournal[];
  progressMessage?: string;
  modelKey?: string | null;
  createdAt?: string;
  domainQuestion?: string | null;
  closureReason?: string | null;
  waitingFor?: string | null;
  canRetry?: boolean;
  modelUsage?: Array<Record<string, string>>;
}

export interface AgentThreadSummary {
  threadId: string;
  title: string;
  preview: string;
  status: AgentThreadStatus;
  updatedAt: string;
  modelKey?: string | null;
  createdAt?: string;
  proposalVersion?: number;
  canApprove?: boolean;
}

export interface AgentThreadPage {
  items: AgentThreadSummary[];
  page: number;
  pageSize: number;
  total: number;
}

export interface AgentModelOption {
  modelKey: string;
  label: string;
  kind: 'single' | 'combination';
}

export interface AgentModelCatalog {
  items: AgentModelOption[];
  defaultModelKey: string | null;
}

export interface CreateAgentThreadRequest {
  message: string;
  modelKey?: string;
}

export interface ClarifyAgentThreadAction {
  action: 'clarify';
  transactionId?: string;
  answer: string;
  proposalVersion: number;
}

export interface EditAgentThreadAction {
  action: 'edit';
  transactionId: string;
  proposalVersion: number;
  transaction: DraftJournalInput;
}

export interface ApproveAgentThreadAction {
  action: 'approve';
  proposalVersion: number;
  requestId?: string;
}

export interface CancelAgentThreadAction {
  action: 'cancel';
  proposalVersion: number;
}

export type AgentThreadAction =
  | ClarifyAgentThreadAction
  | EditAgentThreadAction
  | ApproveAgentThreadAction
  | CancelAgentThreadAction;

export interface AgentEditorDraft {
  key: string;
  transaction: DraftJournalInput;
}
