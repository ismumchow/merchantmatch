import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { useRequests } from "../api/hooks";

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

describe("useRequests", () => {
  afterEach(() => vi.restoreAllMocks());

  it("accumulates pages by cursor and stops when next_cursor is null", async () => {
    const pages = [
      { results: [{ id: 2 }, { id: 1 }], next_cursor: "c1" },
      { results: [{ id: 0 }], next_cursor: null },
    ];
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation((url) =>
      Promise.resolve(new Response(JSON.stringify(String(url).includes("cursor=c1") ? pages[1] : pages[0]))),
    );
    const { result } = renderHook(() => useRequests(), { wrapper });
    await waitFor(() => expect(result.current.data?.pages).toHaveLength(1));
    expect(result.current.hasNextPage).toBe(true);
    await act(async () => {
      await result.current.fetchNextPage();
    });
    await waitFor(() =>
      expect(result.current.data?.pages.flatMap((p) => p.results).map((r) => r.id)).toEqual([2, 1, 0]),
    );
    expect(result.current.hasNextPage).toBe(false);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(String(fetchMock.mock.calls[0][0])).toBe("/api/v1/requests/?limit=50");
  });

  it("passes the method filter through", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify({ results: [], next_cursor: null })));
    const { result } = renderHook(() => useRequests("unmatched"), { wrapper });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(String(fetchMock.mock.calls[0][0])).toContain("method=unmatched");
  });
});
