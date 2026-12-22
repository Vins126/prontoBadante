import type { components } from "@/lib/api/schema";

export type AddressIn = components["schemas"]["AddressIn"];
export type AddressOut = components["schemas"]["AddressOut"];
export type MunicipalityOut = components["schemas"]["MunicipalityOut"];

/** `address` is null when the person gave only the municipality. */
export interface Place {
  municipality: MunicipalityOut | null;
  address: AddressIn | null;
}

export const MAX_HOUSE_NUMBER_LENGTH = 20;

export function placeFromSuggestion(item: AddressOut): Place {
  const { street, house_number, postal_code, lat, lon, municipality } = item;
  return { municipality, address: { street, house_number, postal_code, lat, lon } };
}

/** "Via Emilia Est 100" */
export function formatStreet(address: Pick<AddressIn, "street" | "house_number">): string {
  return [address.street, address.house_number?.trim()].filter(Boolean).join(" ");
}

/** "Via Emilia Est 100, 41121 Modena (MO)", or "Modena (MO) — CAP 41121" without a street. */
export function formatPlace({ municipality, address }: Place): string {
  if (!municipality) return "";
  const town = `${municipality.name} (${municipality.province})`;
  if (!address) return `${town} — CAP ${municipality.cap}`;
  return `${formatStreet(address)}, ${address.postal_code ? `${address.postal_code} ` : ""}${town}`;
}

/** The address as the API wants it: a blank house number means none. */
export function addressPayload(address: AddressIn | null): AddressIn | null {
  if (!address) return null;
  return { ...address, house_number: address.house_number?.trim() || null };
}

/** Restores an address saved in the browser; anything unexpected becomes "no address". */
export function parseAddress(value: unknown): AddressIn | null {
  if (typeof value !== "object" || value === null) return null;
  const raw = value as Record<string, unknown>;
  const text = (item: unknown) => (typeof item === "string" ? item.replace(/\0/g, "") : null);
  const street = text(raw.street);
  if (!street?.trim() || !Number.isFinite(raw.lat) || !Number.isFinite(raw.lon)) return null;
  return {
    street,
    house_number: text(raw.house_number),
    postal_code: text(raw.postal_code),
    lat: raw.lat as number,
    lon: raw.lon as number,
  };
}
