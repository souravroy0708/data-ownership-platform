export type UUID = string;

export interface User {
  id: UUID;
  email: string;
  display_name: string;
  organisation: string | null;
  is_owner: boolean;
  is_requester: boolean;
  is_admin: boolean;
  owner_code: string;
  requester_code: string;
}

export interface TokenOut {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface FieldSpec {
  key: string;
  label: string;
  min?: number;
  max?: number;
  type: "text" | "textarea" | "number" | "select";
  required?: boolean;
  options?: string[];
}

export interface CategorySpec {
  key: string;
  label: string;
  record_fields: FieldSpec[];
  summary_fields: FieldSpec[];
  summary_titles: string[];
}

export interface Catalog {
  categories: CategorySpec[];
  purposes: { key: string; label: string }[];
  countries: string[];
  industries: string[];
  max_upload_mb: number;
}

export type FieldValue = string | number | null;

export interface Limits {
  min_price: number;
  target_price: number | null;
  allowed_purposes: string[];
  max_days: number;
  currency: string;
}

export interface FileOut {
  id: UUID;
  name: string;
  content_type: string;
  size_bytes: number;
  created_at: string;
}

export interface Summary {
  id: UUID;
  record_id: UUID;
  category: string;
  title: string;
  country: string;
  industry: string | null;
  years: number | null;
  fields: Record<string, FieldValue>;
  text: string;
  status: "draft" | "published" | "removed";
  published_at: string | null;
  removed_reason: string | null;
}

export interface RecordOut {
  id: UUID;
  category: string;
  label: string;
  fields: Record<string, FieldValue>;
  files: FileOut[];
  summary: Summary | null;
  active_access: number;
  created_at: string;
  updated_at: string;
}

export interface RecordListItem {
  id: UUID;
  category: string;
  label: string;
  file_count: number;
  summary_status: string | null;
  summary_text: string | null;
  active_access: number;
  updated_at: string;
}

export interface SummaryPreview {
  text: string;
  ok: boolean;
  problems: string[];
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface SearchResult {
  summary_id: UUID;
  profile_code: string;
  category: string;
  title: string;
  text: string;
  country: string;
  industry: string | null;
  years: number | null;
  self_declared: boolean;
  published_at: string | null;
}

export interface Terms {
  price: number | null;
  purpose: string | null;
  days: number | null;
}

export interface Message {
  id: UUID;
  sender: "requester" | "agent" | "owner" | "system";
  body: string;
  proposal: Terms | null;
  created_at: string;
}

export interface Grant {
  id: UUID;
  request_id: UUID;
  record_id: UUID;
  subject: string;
  requester_code: string;
  requester_org: string | null;
  owner_code: string;
  expires_at: string;
  revoked_at: string | null;
  active: boolean;
  created_at: string;
}

export type RequestStatus =
  | "negotiating"
  | "awaiting_owner"
  | "approved"
  | "declined"
  | "expired"
  | "withdrawn"
  | "revoked";

export interface AccessRequest {
  id: UUID;
  scope: "record" | "category" | "profile";
  subject: string;
  category: string | null;
  purpose: string;
  purpose_note: string | null;
  requested_days: number;
  offered_price: number | null;
  terms: Terms;
  currency: string;
  status: RequestStatus;
  owner_code: string;
  requester_code: string;
  requester_org: string | null;
  created_at: string;
  updated_at: string;
  expires_at: string;
  decided_at: string | null;
  access_expires_at: string | null;
  can_accept_terms: boolean;
  limit_warnings: string[];
  messages: Message[];
  grants: Grant[];
}

export interface RecordView {
  grant_id: UUID;
  record_id: UUID;
  owner_code: string;
  category: string;
  label: string;
  fields: Record<string, FieldValue>;
  files: FileOut[];
  self_declared: boolean;
  expires_at: string;
  watermark: string;
  viewer_code: string;
  viewed_at: string | null;
}

export interface Activity {
  id: UUID;
  actor_label: string;
  event_type: string;
  detail: string;
  request_id: UUID | null;
  record_id: UUID | null;
  created_at: string;
}

export interface AdminUser extends User {
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface AdminSummary {
  id: UUID;
  profile_code: string;
  category: string;
  title: string;
  text: string;
  status: string;
  published_at: string | null;
  removed_reason: string | null;
}

export interface Stats {
  users: number;
  owners: number;
  requesters: number;
  records: number;
  published_summaries: number;
  open_requests: number;
  active_grants: number;
}

export interface OwnerOverview {
  records: number;
  published: number;
  awaiting_approval: number;
  negotiating: number;
  active_access: number;
  views_7d: number;
}
