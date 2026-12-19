import { USE_MOCK_API } from '@/shared/config';
import { publicApi } from '@/lib/http';
import type { ImportOptions, ImportPreview, ReferenceDetail, ReferenceImportResult, ReferencePage, ReferenceQuery, ReferenceStatus } from '../types/reference.types';

const path = '/journal-references';

export async function getReferences(query: ReferenceQuery, signal?: AbortSignal) {
  const params = {
    ...query,
    status: query.status === 'ALL' ? undefined : query.status,
    search: query.search?.trim() || undefined,
    dateFrom: query.dateFrom || undefined,
    dateTo: query.dateTo || undefined,
  };
  return (await publicApi.get<ReferencePage>(path, { params, signal })).data;
}

export async function getActiveReferenceCount(signal?: AbortSignal) {
  if (USE_MOCK_API) return null;
  return (await getReferences({ status: 'ACTIVE', pageSize: 1 }, signal)).total;
}

export async function getReference(id: number, signal: AbortSignal) {
  return (await publicApi.get<ReferenceDetail>(path + '/' + id, { signal })).data;
}

export async function changeReferenceStatus(id: number, status: ReferenceStatus) {
  return (await publicApi.patch<ReferenceDetail>(path + '/' + id + '/status', { status })).data;
}

function referenceForm(file: File, options?: ImportOptions, fingerprint?: string) {
  const form = new FormData();
  form.append('file', file);
  if (options) form.append('options', JSON.stringify(options));
  if (fingerprint) form.append('expectedFingerprint', fingerprint);
  return form;
}

const multipart = { headers: { 'Content-Type': false as const }, timeout: 60_000 };

export async function previewReferences(file: File, options?: ImportOptions, signal?: AbortSignal) {
  return (await publicApi.post<ImportPreview>(path + '/preview', referenceForm(file, options), { ...multipart, signal })).data;
}

export async function importReferences(file: File, options: ImportOptions, fingerprint: string, signal?: AbortSignal) {
  return (await publicApi.post<ReferenceImportResult>(path + '/import', referenceForm(file, options, fingerprint), { ...multipart, signal })).data;
}
