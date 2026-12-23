import { useQuery } from "@tanstack/react-query";
import { apiFetch, qs } from "./client";
import type { DailyPoint, Overview } from "./types";

export function useOverview() {
  return useQuery({ queryKey: ["overview"], queryFn: () => apiFetch<Overview>("/stats/overview/") });
}

export function useDaily(days = 30) {
  return useQuery({
    queryKey: ["daily", days],
    queryFn: () => apiFetch<DailyPoint[]>(`/stats/daily/${qs({ days })}`),
  });
}
