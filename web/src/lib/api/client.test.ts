import { describe, expect, it } from "vitest";

import { resolveApiBaseUrl } from "./client";

describe("resolveApiBaseUrl", () => {
  it("follows the page between localhost and 127.0.0.1, so the session cookie is sent", () => {
    expect(resolveApiBaseUrl("http://localhost:8000", "127.0.0.1")).toBe("http://127.0.0.1:8000");
    expect(resolveApiBaseUrl("http://127.0.0.1:8000", "localhost")).toBe("http://localhost:8000");
  });

  it("never touches a real address", () => {
    expect(resolveApiBaseUrl("http://localhost:8000", "localhost")).toBe("http://localhost:8000");
    expect(resolveApiBaseUrl("https://api.example.org", "localhost")).toBe(
      "https://api.example.org",
    );
    expect(resolveApiBaseUrl("http://localhost:8000", "example.org")).toBe("http://localhost:8000");
    expect(resolveApiBaseUrl("http://localhost:8000", undefined)).toBe("http://localhost:8000");
    expect(resolveApiBaseUrl("/api", "localhost")).toBe("/api");
  });
});
