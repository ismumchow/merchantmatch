import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { apiFetch, qs } from "./client";
import type { DailyPoint, EnrichmentRequest, Method, Overview, Page } from "./types";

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
