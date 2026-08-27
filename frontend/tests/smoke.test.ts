import { describe, expect, it } from "vitest";
import { API_BASE } from "../src/lib/api";

describe("ClinTrace frontend smoke", () => {
  it("uses the expected API base URL", () => {
    expect(API_BASE).toBe("http://127.0.0.1:8000/api/v1");
  });

  it("placeholder for future component tests", () => {
    expect(true).toBe(true);
  });
});
