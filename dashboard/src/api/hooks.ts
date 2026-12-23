import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { apiFetch, qs } from "./client";
import type {
  ConfirmResult,
  DailyPoint,
  EnrichmentRequest,
  Merchant,
  Method,
  Overview,
  Page,
  UnmatchedRow,
} from "./types";

export const PAGE_SIZE = 50;

export function useOverview() {
  return useQuery({ queryKey: ["overview"], queryFn: () => apiFetch<Overview>("/stats/overview/") });
}

export function useDaily(days = 30) {
  return useQuery({
    queryKey: ["daily", days],
    queryFn: () => apiFetch<DailyPoint[]>(`/stats/daily/${qs({ days })}`),
  });
}

export function useRequests(method?: Method | "") {
  return useInfiniteQuery({
    queryKey: ["requests", method ?? ""],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      apiFetch<Page<EnrichmentRequest>>(
        `/requests/${qs({ limit: PAGE_SIZE, method: method || undefined, cursor: pageParam })}`,
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export function useUnmatched(limit = 50) {
  return useQuery({
    queryKey: ["unmatched", limit],
    queryFn: () => apiFetch<UnmatchedRow[]>(`/stats/unmatched/${qs({ limit })}`),
  });
}

export function useMerchantSearch(q: string) {
  const debounced = useDebounced(q.trim(), 250);
  return useQuery({
    queryKey: ["merchant-search", debounced],
    queryFn: () => apiFetch<Page<Merchant>>(`/merchants/${qs({ q: debounced })}`),
    enabled: debounced.length >= 2,
    staleTime: 60_000,
  });
}

export function useConfirm() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ requestId, merchantId }: { requestId: number; merchantId: number }) =>
      apiFetch<ConfirmResult>(`/enrich/${requestId}/confirm/`, {
        method: "POST",
        body: JSON.stringify({ merchant_id: merchantId }),
      }),
    onSuccess: () => {
      for (const key of ["unmatched", "overview", "daily", "requests"]) {
        void qc.invalidateQueries({ queryKey: [key] });
      }
    },
  });
}

function useDebounced<T>(value: T, delayMs: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), delayMs);
    return () => clearTimeout(t);
  }, [value, delayMs]);
  return v;
}

export function useEnrich() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (descriptors: string[]): Promise<EnrichmentRequest[]> => {
      if (descriptors.length === 1) {
        const one = await apiFetch<EnrichmentRequest>("/enrich/", {
          method: "POST",
          body: JSON.stringify({ descriptor: descriptors[0] }),
        });
        return [one];
      }
      return apiFetch<EnrichmentRequest[]>("/enrich/batch/", {
        method: "POST",
        body: JSON.stringify({ descriptors }),
      });
    },
    onSuccess: () => {
      for (const key of ["overview", "daily", "requests", "unmatched"]) {
        void qc.invalidateQueries({ queryKey: [key] });
      }
    },
  });
}
