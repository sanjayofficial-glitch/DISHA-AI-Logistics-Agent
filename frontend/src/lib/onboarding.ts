/** Onboarding vocabulary shared by the wizard and the portals.
 *
 * Mirrors the backend contract: DishaUserStore.user_profiles (role, base
 * city, cargo/truck type, capacity, corridors, facilities, service mode).
 * Facility keys are the exact keys MemoryStore.seed_onboarding_facts knows
 * how to turn into long-term memory facts.
 */
import type { OnboardingRole, ServicePreference } from "./api";

export interface CityOption {
  name: string;
  state: string;
}

/** East-India freight network (same canonical list as the backend cities.json). */
export const CITIES: CityOption[] = [
  { name: "Rourkela", state: "Odisha" },
  { name: "Ranchi", state: "Jharkhand" },
  { name: "Kolkata", state: "West Bengal" },
  { name: "Jamshedpur", state: "Jharkhand" },
  { name: "Bhubaneswar", state: "Odisha" },
  { name: "Cuttack", state: "Odisha" },
  { name: "Patna", state: "Bihar" },
  { name: "Siliguri", state: "West Bengal" },
  { name: "Durgapur", state: "West Bengal" },
  { name: "Asansol", state: "West Bengal" },
  { name: "Paradip", state: "Odisha" },
  { name: "Nagpur", state: "Maharashtra" },
  { name: "Raipur", state: "Chhattisgarh" },
  { name: "Bhilai", state: "Chhattisgarh" },
  { name: "Bilaspur", state: "Chhattisgarh" },
  { name: "Gaya", state: "Bihar" },
  { name: "Dhanbad", state: "Jharkhand" },
  { name: "Bokaro", state: "Jharkhand" },
  { name: "Balasore", state: "Odisha" },
  { name: "Berhampur", state: "Odisha" },
  { name: "Sambalpur", state: "Odisha" },
  { name: "Jharsuguda", state: "Odisha" },
  { name: "Angul", state: "Odisha" },
];

export const LANGUAGES = ["Hindi", "Odia", "Hinglish", "English"];

export const SHIPPER_CARGO = [
  "Steel Coils",
  "Coal",
  "Iron Ore",
  "Cement",
  "Fertilizer",
  "Food Grains",
  "Machinery",
  "Containers",
  "Scrap",
  "Sponge Iron",
];

export interface TruckTypeOption {
  value: string;
  label: string;
  hint: string;
  defaultCapacity: number;
}

export const TRUCK_TYPES: TruckTypeOption[] = [
  { value: "10_Wheeler", label: "10-Wheeler", hint: "Short haul · up to ~16T", defaultCapacity: 16 },
  { value: "12_Wheeler", label: "12-Wheeler", hint: "Regional · up to ~20T", defaultCapacity: 20 },
  { value: "14_Wheeler", label: "14-Wheeler", hint: "Long haul · up to ~25T", defaultCapacity: 25 },
  { value: "40ft_Trailer", label: "40ft Trailer", hint: "Bulk · up to ~30T", defaultCapacity: 30 },
  { value: "Container", label: "Container", hint: "Port / ICD · up to ~28T", defaultCapacity: 28 },
];

export const PERMIT_ZONES = [
  "Odisha",
  "Jharkhand",
  "West Bengal",
  "Bihar",
  "Chhattisgarh",
  "Maharashtra",
];

export interface FacilityOption {
  key: string;
  label: string;
  hint: string;
}

export const SHIPPER_FACILITIES: FacilityOption[] = [
  { key: "crane_loading", label: "Crane loading", hint: "Heavy cargo can be lifted" },
  { key: "forklift", label: "Forklift", hint: "Palletised loading" },
  { key: "gate_24x7", label: "24×7 gate", hint: "Night entry allowed" },
  { key: "weighbridge", label: "Weighbridge", hint: "On-site weight check" },
];

export const TRUCKER_FACILITIES: FacilityOption[] = [
  { key: "gps_enabled", label: "Live GPS", hint: "Location shared in transit" },
  { key: "tarpaulin_cover", label: "Tarpaulin cover", hint: "Weather-protected body" },
  { key: "national_permit", label: "National permit", hint: "Inter-state authorisation" },
  { key: "fastag", label: "FASTag", hint: "Toll payments ready" },
];

export const FACILITY_LABELS: Record<string, string> = Object.fromEntries(
  [...SHIPPER_FACILITIES, ...TRUCKER_FACILITIES].map((f) => [f.key, f.label]),
);

export interface ServiceOption {
  value: ServicePreference;
  label: string;
  description: string;
}

export const SERVICE_OPTIONS: ServiceOption[] = [
  {
    value: "fastest_dispatch",
    label: "Fastest Match",
    description: "Prioritise speed — rank the nearest eligible truck first.",
  },
  {
    value: "best_rate",
    label: "Best Price",
    description: "Prioritise rate — surface the lowest-cost matching loads and trucks.",
  },
  {
    value: "verified_gps",
    label: "Premium Verified Only",
    description: "Only show GPS-verified trucks with a tracked reliability record.",
  },
];

export function facilitiesForRole(role: OnboardingRole): FacilityOption[] {
  return role === "shipper" ? SHIPPER_FACILITIES : TRUCKER_FACILITIES;
}

export function serviceLabel(value: string | null | undefined): string {
  return SERVICE_OPTIONS.find((s) => s.value === value)?.label ?? "Not set";
}

export function facilityLabels(facilities: Record<string, boolean> | undefined): string[] {
  if (!facilities) return [];
  return Object.entries(facilities)
    .filter(([, on]) => on)
    .map(([key]) => FACILITY_LABELS[key] ?? key.replace(/^permit_/, "").replace(/_/g, " ") + " permit");
}
