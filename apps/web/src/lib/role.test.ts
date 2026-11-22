import { describe, expect, it } from "vitest";
import { roleFromClaims, seededRoles } from "./role";

describe("role home routing", () => {
  it("supports all seeded roles", () => {
    expect(seededRoles).toEqual(["admin", "expert", "fde", "customer"]);
    for (const role of seededRoles) {
      expect(roleFromClaims([role])).toBe(role);
    }
  });

  it("uses the highest-priority FDIQ role when multiple roles are present", () => {
    expect(roleFromClaims(["customer", "expert"])).toBe("expert");
  });

  it("defaults unknown claims to the least-privileged workspace", () => {
    expect(roleFromClaims(["offline_access"])).toBe("customer");
  });
});
