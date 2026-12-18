import type { Job } from '../data/jobs';
import type { ProfileData } from './profile';
import type { AnswerMap } from './wizard';
import { markServerDown, requestFinished, requestStarted } from './serverStatus';

export const API_BASE = ((import.meta as any).env?.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '');
const ACCESS_KEY = 'applyease:access-token';
const REFRESH_KEY = 'applyease:refresh-token';

export function getAccessToken(): string | null { try { return localStorage.getItem(ACCESS_KEY); } catch { return null; } }
export function setTokens(access: string, refresh: string) { try { localStorage.setItem(ACCESS_KEY, access); localStorage.setItem(REFRESH_KEY, refresh); } catch {} }
export function clearTokens() { try { localStorage.removeItem(ACCESS_KEY); localStorage.removeItem(REFRESH_KEY); } catch {} }

export const SESSION_EXPIRED_EVENT = 'applyease:session-expired';

// Refresh tokens rotate, so parallel 401s must share ONE refresh request.
// Otherwise the second request replays an already-rotated token and signs the user out.
let refreshing: Promise<string | null> | null = null;

async function doRefresh(): Promise<string | null> {
  try {
    const rt = localStorage.getItem(REFRESH_KEY); if (!rt) return null;
    const r = await fetch(`${API_BASE}/auth/refresh`, { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({ refresh_token: rt }) });
    if (!r.ok) { clearTokens(); return null; }
    const data = await r.json(); setTokens(data.access_token, data.refresh_token); return data.access_token;
  } catch { return null; }
}

function refresh(): Promise<string | null> {
  if (!refreshing) refreshing = doRefresh().finally(() => { refreshing = null; });
  return refreshing;
}

/** FastAPI returns `detail` as a string, or as a list of objects for validation errors. */
function errorMessage(body: any, status: number): string {
  const detail = body?.detail ?? body?.message;
  if (typeof detail === 'string' && detail) return detail;
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0];
    const field = Array.isArray(first?.loc) ? String(first.loc[first.loc.length - 1]) : '';
    return `${field ? field + ': ' : ''}${first?.msg || 'The request was not valid.'}`;
  }
  return `API request failed (${status})`;
}

const RETRY_DELAYS_MS = [2000, 3000, 5000, 8000, 13000, 20000];
const RETRYABLE_STATUS = new Set([502, 503, 504]);
const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/**
 * fetch that is patient with a sleeping free-tier server. Reads (GET/HEAD) are retried with backoff when the server
 * is not up yet; writes are never repeated automatically. Retries only happen in the browser.
 */
async function fetchPatiently(url: string, init: RequestInit): Promise<Response> {
  const method = (init.method || 'GET').toUpperCase();
  const retries = typeof window !== 'undefined' && (method === 'GET' || method === 'HEAD') ? RETRY_DELAYS_MS : [];
  requestStarted();
  for (let attempt = 0; ; attempt++) {
    try {
      const response = await fetch(url, init);
      if (!RETRYABLE_STATUS.has(response.status) || attempt >= retries.length) {
        requestFinished(true);
        return response;
      }
    } catch (error) {
      if (attempt >= retries.length) {
        requestFinished(false);
        markServerDown();
        throw error;
      }
    }
    await sleep(retries[attempt]);
  }
}

/** Fire-and-forget request that wakes a sleeping server as soon as someone lands on the site. */
export function warmUpServer(): void {
  void request('/health').catch(() => undefined);
}

async function request(path: string, init: RequestInit = {}, retry = true): Promise<Response> {
  const headers = new Headers(init.headers || {});
  // For uploads the browser must set the multipart boundary itself.
  if (!(init.body instanceof FormData)) headers.set('Content-Type', 'application/json');
  const token = getAccessToken(); if (token) headers.set('Authorization', `Bearer ${token}`);
  const response = await fetchPatiently(`${API_BASE}${path}`, {...init, headers});
  if (response.status === 401 && retry && token) {
    if (await refresh()) return request(path, init, false);
    if (typeof window !== 'undefined') window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
  }
  return response;
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await request(path, init);
  const text = await response.text();
  let body: any = null; try { body = text ? JSON.parse(text) : null; } catch { body = text; }
  if (!response.ok) throw new Error(errorMessage(body, response.status));
  return body as T;
}

export type ApiAuthResult = { access_token:string; refresh_token:string; user:{id:number;email:string;name:string} };
export async function apiRegister(name:string,email:string,password:string){ return apiFetch<ApiAuthResult>('/auth/register',{method:'POST',body:JSON.stringify({name,email,password})}); }
export async function apiLogin(email:string,password:string){ return apiFetch<ApiAuthResult>('/auth/login',{method:'POST',body:JSON.stringify({email,password})}); }
export async function apiLogout(){ try { await apiFetch('/auth/logout',{method:'POST'}); } finally { clearTokens(); } }
export async function apiGetProfile(){ return apiFetch<ProfileData>('/profile'); }
export async function apiSaveProfile(data:ProfileData){ return apiFetch<ProfileData>('/profile',{method:'PATCH',body:JSON.stringify({data})}); }
export async function apiGetJobs(){ return apiFetch<Job[]>('/jobs'); }
export async function apiGetJob(id:string){ return apiFetch<Job>(`/jobs/${encodeURIComponent(id)}`); }
export async function apiAnalyzeJob(id:string){ return apiFetch<{job:Job;analysis:any;status:string}>(`/jobs/${encodeURIComponent(id)}/analyze`,{method:'POST'}); }
export async function apiImportJob(text:string){ return apiFetch<{job:Job;analysis:any;status:string}>('/jobs/import',{method:'POST',body:JSON.stringify({text})}); }
export async function apiGetDraft(jobId:string){ return apiFetch<{jobId:string;step:number;answers:AnswerMap;savedAt:string|null}>(`/applications/${encodeURIComponent(jobId)}/draft`); }
export async function apiSaveDraft(jobId:string,step:number,answers:AnswerMap){ return apiFetch(`/applications/${encodeURIComponent(jobId)}/draft`,{method:'PATCH',body:JSON.stringify({step,answers})}); }
export async function apiConfirm(jobId:string){ return apiFetch<{confirmed:boolean;confirmedAt:string}>(`/applications/${encodeURIComponent(jobId)}/confirm`,{method:'POST',body:JSON.stringify({acknowledge:true})}); }
export async function apiSubmit(jobId:string){ return apiFetch<{jobId:string;reference:string;submittedAt:string;status:'Submitted'}>(`/applications/${encodeURIComponent(jobId)}/submit`,{method:'POST',body:JSON.stringify({})}); }
export async function apiGetSubmission(jobId:string){ return apiFetch<{jobId:string;reference:string;submittedAt:string;status:'Submitted'}>(`/applications/${encodeURIComponent(jobId)}/submission`); }
export async function apiGetApplications(){ return apiFetch<any[]>('/applications'); }
export async function apiGetDisclosure(){ return apiFetch<{enabled:boolean; payload?:{note?:string}}>('/settings/disclosure'); }
export async function apiSaveDisclosure(enabled:boolean,payload:Record<string,unknown>={}){ return apiFetch('/settings/disclosure',{method:'PUT',body:JSON.stringify({enabled,payload})}); }

export type StoredFileInfo = { id: string; name: string; size: number; contentType: string; uploadedAt: string | null };
export async function apiUploadResume(file: File){ const body = new FormData(); body.append('file', file); return apiFetch<StoredFileInfo>('/files/resume',{method:'POST',body}); }
export async function apiDeleteFile(id:string){ return apiFetch<{deleted:boolean}>(`/files/${encodeURIComponent(id)}`,{method:'DELETE'}); }
export async function apiDownloadFile(id:string): Promise<Blob> {
  const response = await request(`/files/${encodeURIComponent(id)}/download`);
  if (!response.ok) throw new Error('The file could not be downloaded.');
  return response.blob();
}

export type JobSearchResult = { items: Job[]; total: number; page: number; pageSize: number; types: string[] };
export type JobSearchParams = { q?: string; location?: string; types?: string[]; page?: number; pageSize?: number };
export async function apiSearchJobs(p: JobSearchParams = {}) {
  const qs = new URLSearchParams();
  if (p.q) qs.set('q', p.q);
  if (p.location) qs.set('location', p.location);
  if (p.types?.length) qs.set('types', p.types.join('|'));
  qs.set('page', String(p.page || 1));
  qs.set('page_size', String(p.pageSize || 20));
  return apiFetch<JobSearchResult>(`/jobs/search?${qs.toString()}`);
}
export type FeedStatus = { enabled: boolean; source: string; sourceUrl: string; lastSyncedAt: string | null; count: number };
export async function apiFeedStatus(){ return apiFetch<FeedStatus>('/jobs/feed/status'); }
export async function apiFeedRefresh(){ return apiFetch<FeedStatus & { refreshed: boolean; added?: number; removed?: number }>('/jobs/feed/refresh',{method:'POST'}); }

export type SessionInfo = { id: string; device: string; createdAt: string | null; lastUsedAt: string | null; current: boolean };
export async function apiSessions(){ return apiFetch<SessionInfo[]>('/auth/sessions'); }
export async function apiRevokeSession(id: string){ return apiFetch<{revoked:boolean}>(`/auth/sessions/${encodeURIComponent(id)}`,{method:'DELETE'}); }
export async function apiLogoutAll(){ return apiFetch<{ok:boolean}>('/auth/logout-all',{method:'POST'}); }
