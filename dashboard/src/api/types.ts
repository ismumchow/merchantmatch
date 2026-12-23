export type Method = "exact" | "trigram" | "confirmed" | "unmatched";
export const METHODS: Method[] = ["exact", "trigram", "confirmed", "unmatched"];

export interface MerchantSummary {
  id: number;
  name: string;
  slug: string;
  category: string;
}

export interface Merchant extends MerchantSummary {
  city: string;
  state: string;
}

export interface Location {
  city: string | null;
  state: string | null;
}

export interface EnrichmentRequest {
  id: number;
  raw_descriptor: string;
  normalized_descriptor: string;
  tokens_removed: string[];
  merchant: MerchantSummary | null;
  matched_alias?: string | null;
  location: Location | null;
  method: Method;
  confidence: number;
  latency_ms: number;
  created_at: string;
}

export interface Page<T> {
  results: T[];
  next_cursor: string | null;
}

export interface Overview {
  total: number;
  matched: number;
  match_rate: number;
  by_method: Record<Method, number>;
  avg_latency_ms: number;
  p95_latency_ms: number;
}

export interface DailyPoint {
  day: string;
  total: number;
  matched: number;
  match_rate: number;
}

export interface UnmatchedRow {
  normalized_descriptor: string;
  count: number;
  latest_request_id: number;
  sample_raw: string;
}

export interface WhoAmI {
  key: string;
  name: string;
}

export interface ConfirmResult {
  updated: number;
  alias: string;
  merchant_id: number;
}
