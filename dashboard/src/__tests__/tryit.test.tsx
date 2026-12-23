import { render, screen } from "@testing-library/react";
import { ResultCard } from "../pages/TryIt";

it("renders merchant, method and removed tokens for a result", () => {
  render(
    <ResultCard
      result={{
        id: 1,
        raw_descriptor: "SQ *BLUE BOTTLE COF CA",
        normalized_descriptor: "BLUE BOTTLE COF",
        tokens_removed: ["SQ *", "CA"],
        merchant: { id: 1, name: "Blue Bottle Coffee", slug: "blue-bottle-coffee", category: "Coffee" },
        matched_alias: "BLUE BOTTLE COF",
        location: { city: null, state: "CA" },
        method: "exact",
        confidence: 1,
        latency_ms: 3,
        created_at: "2026-01-01T00:00:00Z",
      }}
    />,
  );
  expect(screen.getByText("Blue Bottle Coffee")).toBeInTheDocument();
  expect(screen.getByText("exact")).toBeInTheDocument();
  expect(screen.getByText("SQ *")).toBeInTheDocument();
  expect(screen.getByText("CA", { selector: ".chip" })).toBeInTheDocument();
});

it("renders an unmatched result without a merchant", () => {
  render(
    <ResultCard
      result={{
        id: 2,
        raw_descriptor: "POS DEBIT 1234",
        normalized_descriptor: "POS DEBIT",
        tokens_removed: ["1234"],
        merchant: null,
        location: null,
        method: "unmatched",
        confidence: 0,
        latency_ms: 1,
        created_at: "2026-01-01T00:00:00Z",
      }}
    />,
  );
  expect(screen.getByText("unmatched")).toBeInTheDocument();
  expect(screen.getByText(/no merchant/i)).toBeInTheDocument();
});
