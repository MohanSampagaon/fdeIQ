export const seededRoles = ["admin", "expert", "fde", "customer"] as const;

export type FdiqRole = (typeof seededRoles)[number];

export function roleFromClaims(roles: readonly string[]): FdiqRole {
  return seededRoles.find((role) => roles.includes(role)) ?? "customer";
}
