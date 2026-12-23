import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import TryIt from "../pages/TryIt";
import Unmatched from "../pages/Unmatched";

function wrap(ui: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

afterEach(() => vi.restoreAllMocks());

describe("TryIt", () => {
  it("refuses more than 100 lines and says so instead of truncating", async () => {
    wrap(<TryIt />);
    const box = screen.getByRole("textbox");
    await userEvent.clear(box);
    await userEvent.click(box);
    await userEvent.paste(Array.from({ length: 101 }, (_, i) => `LINE ${i}`).join("\n"));
    expect(screen.getByRole("button", { name: /enrich/i })).toBeDisabled();
    expect(screen.getByText(/101 lines/)).toBeInTheDocument();
    expect(screen.getByText(/at most 100/)).toBeInTheDocument();
  });
});

describe("Unmatched", () => {
  it("shows the error and keeps the picker open when confirm fails, without an unhandled rejection", async () => {
    const rejections: unknown[] = [];
    const onRejection = (e: PromiseRejectionEvent) => { rejections.push(e.reason); e.preventDefault(); };
    window.addEventListener("unhandledrejection", onRejection);
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const u = String(url);
      if (u.includes("/stats/unmatched/")) return Promise.resolve(json([{ normalized_descriptor: "NOPE NOPE", count: 3, latest_request_id: 7, sample_raw: "nope nope" }]));
      if (u.includes("/merchants/?") ) return Promise.resolve(json({ results: [{ id: 1, name: "Uber", slug: "uber", category: "Rideshare", city: "", state: "" }], next_cursor: null }));
      if (u.includes("/confirm/") && init?.method === "POST") return Promise.resolve(json({ detail: "boom" }, 500));
      return Promise.resolve(json({}, 404));
    });
    wrap(<Unmatched />);
    await userEvent.click(await screen.findByRole("button", { name: /map to merchant/i }));
    await userEvent.type(screen.getByPlaceholderText(/search merchants/i), "uber");
    await userEvent.click(await screen.findByRole("button", { name: /^Uber/ }));
    await waitFor(() => expect(screen.getByText(/could not save/i)).toBeInTheDocument());
    expect(screen.getByPlaceholderText(/search merchants/i)).toBeInTheDocument(); // picker still open
    await new Promise((r) => setTimeout(r, 50));
    window.removeEventListener("unhandledrejection", onRejection);
    expect(rejections).toEqual([]);
  });
});
