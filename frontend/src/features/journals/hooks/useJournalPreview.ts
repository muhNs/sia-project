import { useSyncExternalStore } from 'react';
import { createJournalDummyData, journalDummyAccounts } from '../data/journalDummy';
import type { Journal, JournalDraftPayload, JournalSource } from '../types/journal.types';

// UI-only memory: survives navigation between journal pages and resets on reload.
let journals = createJournalDummyData();
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

function publish(next: Journal[]) {
  journals = next;
  listeners.forEach(listener => listener());
}

function makeLines(input: JournalDraftPayload) {
  return input.lines.map((line, index) => {
    const account = journalDummyAccounts.find(item => item.code === line.accountCode)!;
    return {
      ...line,
      id: index + 1,
      accountCode: line.accountCode,
      accountName: account.name,
    };
  });
}

export function nextPreviewSequence() {
  return Math.max(0, ...journals.map(journal => {
    const match = /^TRX-(\d+)$/.exec(journal.transactionCode);
    return match ? Number(match[1]) : 0;
  })) + 1;
}

function addDrafts(inputs: JournalDraftPayload[], source: JournalSource = 'MANUAL') {
  let id = Math.max(0, ...journals.map(journal => journal.id));
  const created = inputs.map(input => ({
    ...input,
    id: ++id,
    type: 'GENERAL' as const,
    status: 'DRAFT' as const,
    source,
    createdBy: 2,
    createdByName: 'Akuntan Demo',
    createdAt: new Date().toISOString(),
    lines: makeLines(input),
  }));
  publish([...created, ...journals]);
  return created.map((journal) => journal.id);
}

function editDraft(id: number, input: JournalDraftPayload) {
  publish(journals.map(journal => journal.id === id && journal.status === 'DRAFT'
    ? { ...journal, ...input, lines: makeLines(input) }
    : journal));
}

function deleteDraft(id: number) {
  publish(journals.filter(journal => journal.id !== id || journal.status !== 'DRAFT'));
}

function postDraft(id: number) {
  publish(journals.map(journal => journal.id === id && journal.status === 'DRAFT'
    ? { ...journal, status: 'POSTED' as const }
    : journal));
}

const getSnapshot = () => journals;

export function useJournalPreview() {
  const items = useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
  return {
    journals: items,
    accounts: journalDummyAccounts,
    addDrafts,
    editDraft,
    deleteDraft,
    postDraft,
    reset: () => publish(createJournalDummyData()),
  };
}
