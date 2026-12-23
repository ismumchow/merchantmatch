import { apiFetch, ApiError, setApiKey } from "../api/client";

describe("apiFetch", () => {
  afterEach(() => vi.restoreAllMocks());

  it("sends the key header and unwraps JSON", async () => {
    setApiKey("abc");
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify({ ok: 1 }), { status: 200 }));
    await expect(apiFetch("/health/")).resolves.toEqual({ ok: 1 });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/health/");
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(new Headers(init.headers).get("X-Api-Key")).toBe("abc");
  });

  it("throws ApiError with status and body on failure", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "nope" }), { status: 401 }),
    );
    const err = (await apiFetch("/whoami/").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(401);
    expect(err.body).toEqual({ detail: "nope" });
  });
});
