export const API_BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") || "http://localhost:8000";

export const CATEGORIES = ["top", "bottom", "dress", "outerwear", "shoes", "bag", "accessory"] as const;
export type Category = (typeof CATEGORIES)[number];

export interface ClosetItem {
  item_id: string;
  category?: Category | string;
  type?: string;
  color?: string;
  style_tags?: string[];
  description?: string;
  image_id?: string;
  photo_url?: string | null;
}

export interface Listing {
  id: string;
  title: string;
  price: number;
  currency?: string;
  image_url?: string | null;
  url?: string | null;
  seller?: string | null;
  condition?: string[];
  available?: boolean;
  source?: "shopify" | "fallback_dataset" | string;
  size?: string;
  size_status?: "match" | "unverified";
}

export interface Outfit {
  title: string;
  why: string;
  closet_items: ClosetItem[];
  listings: Listing[];
  total_price: number;
  budget_max: number | null;
  single?: boolean; // one item on its own ("find me a fall boot"), not an outfit
}

export interface UploadError {
  position: number;
  image_id: string;
  reason: string;
}

export interface ChatResult {
  reply: string;
  outfits: Outfit[];
  listings: Listing[];
  search_source: "shopify" | "fallback_dataset" | null;
  trace: { tool: string; args: unknown; ok: boolean }[];
  hit_tool_limit: boolean;
  closet: ClosetItem[];
  upload_errors?: UploadError[];
  closet_photo_errors?: { image_id: string; reason: string }[];
}

export type StreamEvent =
  | { type: "tool_start"; tool: string; label: string }
  | { type: "tool_end"; tool: string; ok: boolean }
  | ({ type: "result" } & ChatResult)
  | { type: "error"; message: string };

export interface StyleProfile {
  tags?: string[];
  colors?: string[];
  summary?: string;
}

export interface FeedbackEntry {
  rating: "up" | "down";
  listing_ids: string[];
  titles: string[];
  outfit_title?: string | null;
  note?: string | null;
  at: number;
  closet_item_ids?: string[];
}

export interface UserRecord {
  style_profile: StyleProfile | null;
  preferences: { budget_max?: number | null; size?: string | null; shop_for?: string | null };
  feedback: FeedbackEntry[];
  closet: ClosetItem[];
}

export interface HistoryTurn {
  role: "user" | "assistant";
  content: string;
}

export interface ChatRequest {
  user_id: string;
  message: string;
  budget_max: number | null;
  size: string | null;
  /** "womens", "mens" or null for all. Saved with the other preferences and added to searches. */
  shop_for?: string | null;
  history: HistoryTurn[];
  images: { id: string; data: string }[];
}

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, detail: unknown, message: string) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

function describe(status: number, detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  if (Array.isArray(detail)) {
    return detail.map((d) => (d && typeof d === "object" && "msg" in d ? String(d.msg) : String(d))).join(" ");
  }
  if (status === 502) return "The stylist stepped out. Try again.";
  return `Request failed (${status}).`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(API_BASE + path, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    });
  } catch {
    throw new ApiError(0, null, "The wire is down. Is the server running on " + API_BASE + "?");
  }
  if (!res.ok) {
    let detail: unknown = null;
    try {
      detail = (await res.json()).detail;
    } catch {
      /* body was not JSON */
    }
    throw new ApiError(res.status, detail, describe(res.status, detail));
  }
  return res.json() as Promise<T>;
}

const enc = encodeURIComponent;

export const api = {
  health: () => request<{ ok: boolean }>("/health"),
  getUser: (userId: string) => request<UserRecord>(`/users/${enc(userId)}`),
  deleteUser: (userId: string) => request<{ deleted: boolean }>(`/users/${enc(userId)}`, { method: "DELETE" }),
  getCloset: (userId: string) => request<{ items: ClosetItem[] }>(`/closet/${enc(userId)}`),
  editItem: (userId: string, itemId: string, changes: Partial<ClosetItem>) =>
    request<ClosetItem>(`/closet/${enc(userId)}/${enc(itemId)}`, { method: "PATCH", body: JSON.stringify(changes) }),
  deleteItem: (userId: string, itemId: string) =>
    request<{ deleted: boolean }>(`/closet/${enc(userId)}/${enc(itemId)}`, { method: "DELETE" }),
  feedback: (body: {
    user_id: string;
    rating: "up" | "down";
    listing_ids: string[];
    titles: string[];
    outfit_title?: string;
    note?: string;
  }) => request<{ saved: boolean; feedback: FeedbackEntry }>("/feedback", { method: "POST", body: JSON.stringify(body) }),
  chat: (body: ChatRequest) => request<ChatResult>("/chat", { method: "POST", body: JSON.stringify(body) }),
};

export function photoSrc(path?: string | null): string | null {
  if (!path) return null;
  return /^(https?|data|blob):/.test(path) ? path : API_BASE + path;
}

export function isShopUrl(url?: string | null): url is string {
  return !!url && /^https?:\/\//i.test(url);
}

/** POST /chat/stream and read the server-sent events with fetch, since EventSource can't POST. */
export async function streamChat(
  body: ChatRequest,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<ChatResult> {
  let res: Response;
  try {
    res = await fetch(API_BASE + "/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, null, "The wire is down. Is the server running on " + API_BASE + "?");
  }
  if (!res.ok) {
    let detail: unknown = null;
    try {
      detail = (await res.json()).detail;
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail, describe(res.status, detail));
  }
  if (!res.body) return api.chat(body);

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    let cut: number;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const chunk = buffer.slice(0, cut).trim();
      buffer = buffer.slice(cut + 2);
      if (!chunk.startsWith("data:")) continue;
      const event = JSON.parse(chunk.slice(5).trim()) as StreamEvent;
      onEvent(event);
      if (event.type === "result") {
        const { type: _type, ...result } = event;
        return result as ChatResult;
      }
      if (event.type === "error") throw new ApiError(502, event.message, "The stylist stepped out: " + event.message);
    }
    if (done) break;
  }
  throw new ApiError(0, null, "The line went dead. Try again.");
}
