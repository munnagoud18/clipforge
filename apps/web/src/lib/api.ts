import { getSession, signOut } from "next-auth/react";
import type {
  ClipItem,
  ProjectDetail,
  ProjectOptions,
  ProjectSummary,
  UsageStats,
  VideoMetadata,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || (typeof window !== "undefined" ? "/backend" : "http://127.0.0.1:8000");

async function getAuthHeaders(): Promise<Record<string, string>> {
  const session = await getSession();
  const token = (session as { apiToken?: string } | null)?.apiToken;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export async function getApiToken(): Promise<string | null> {
  const session = await getSession();
  return (session as { apiToken?: string } | null)?.apiToken ?? null;
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const authHeaders = await getAuthHeaders();
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders,
      ...(init.headers || {}),
    },
  });

  if (!res.ok) {
    if (res.status === 401 && typeof window !== "undefined") {
      await signOut({ callbackUrl: "/login" });
    }
    let msg = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      msg = errBody.detail || errBody.message || msg;
    } catch {
      // keep fallback
    }
    throw new Error(msg);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const clipApi = {
  validateUrl: (url: string) =>
    apiFetch<VideoMetadata>("/api/projects/validate-url", {
      method: "POST",
      body: JSON.stringify({ url }),
    }),

  presignUpload: (filename: string, contentType: string, fileSizeBytes: number) =>
    apiFetch<{ upload_url: string; s3_key: string; expires_in: number }>("/api/uploads/presign", {
      method: "POST",
      body: JSON.stringify({
        filename,
        content_type: contentType,
        file_size_bytes: fileSizeBytes,
      }),
    }),

  createProject: (payload: {
    url?: string;
    source_s3_key?: string;
    title?: string;
    duration?: number;
    thumbnail?: string | null;
    channel?: string | null;
    tos_accepted: boolean;
    options: ProjectOptions;
  }) =>
    apiFetch<ProjectDetail>("/api/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createBatchProjects: (urls: string[], tosAccepted: boolean, options: ProjectOptions) =>
    apiFetch<ProjectDetail[]>("/api/projects/batch", {
      method: "POST",
      body: JSON.stringify({ urls, tos_accepted: tosAccepted, options }),
    }),

  listProjects: () => apiFetch<ProjectSummary[]>("/api/projects"),
  getProject: (id: string) => apiFetch<ProjectDetail>(`/api/projects/${id}`),
  retryProject: (id: string) => apiFetch<ProjectDetail>(`/api/projects/${id}/retry`, { method: "POST" }),
  getSharedProject: (token: string) => apiFetch<ProjectDetail>(`/api/projects/share/${token}`),
  deleteProject: (id: string) => apiFetch<void>(`/api/projects/${id}`, { method: "DELETE" }),

  getClip: (id: string) => apiFetch<ClipItem>(`/api/clips/${id}`),
  updateClip: (id: string, body: Record<string, unknown>) =>
    apiFetch<ClipItem>(`/api/clips/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  renderClip: (id: string) => apiFetch<ClipItem>(`/api/clips/${id}/render`, { method: "POST" }),
  downloadClip: (id: string) =>
    apiFetch<{ download_url: string; filename: string }>(`/api/clips/${id}/download`),
  regenerateCopy: (id: string, tone = "punchy") =>
    apiFetch<ClipItem>(`/api/clips/${id}/regenerate-copy`, {
      method: "POST",
      body: JSON.stringify({ tone }),
    }),
  mergeClips: (id: string, secondClipId: string) =>
    apiFetch<ClipItem>(`/api/clips/${id}/merge`, {
      method: "POST",
      body: JSON.stringify({ second_clip_id: secondClipId }),
    }),
  splitClip: (id: string, splitAt: number) =>
    apiFetch<ClipItem[]>(`/api/clips/${id}/split`, {
      method: "POST",
      body: JSON.stringify({ split_at: splitAt }),
    }),

  getUsage: () => apiFetch<UsageStats>("/api/usage"),
  getMe: () =>
    apiFetch<{
      id: string;
      email: string;
      name?: string;
      plan: string;
      webhook_url?: string;
      email_notifications: boolean;
    }>("/api/auth/me"),
  updateSettings: (body: { name?: string; webhook_url?: string; email_notifications?: boolean }) =>
    apiFetch("/api/auth/settings", { method: "PATCH", body: JSON.stringify(body) }),
  createCheckout: () => apiFetch<{ checkout_url: string }>("/api/stripe/checkout", { method: "POST" }),
  createPortal: () => apiFetch<{ portal_url: string }>("/api/stripe/portal", { method: "POST" }),

  submitDmca: (body: {
    reporter_name: string;
    reporter_email: string;
    target_url: string;
    project_id?: string;
    work_description: string;
    good_faith_confirmed: boolean;
    signature: string;
  }) => apiFetch<{ id: string; message: string }>("/api/dmca", { method: "POST", body: JSON.stringify(body) }),

  register: (email: string, password: string, name?: string) =>
    apiFetch("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, name }),
    }),
};

export function formatTimecode(sec: number): string {
  const s = Math.max(0, Math.floor(sec));
  const hrs = Math.floor(s / 3600);
  const mins = Math.floor((s % 3600) / 60);
  const rem = s % 60;
  if (hrs > 0) return `${hrs}:${String(mins).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
  return `${mins}:${String(rem).padStart(2, "0")}`;
}
