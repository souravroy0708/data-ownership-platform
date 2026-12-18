import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { Catalog, Limits } from "@/api/types";

export function useCatalog() {
  return useQuery({
    queryKey: ["catalog"],
    queryFn: async () => (await api.get<Catalog>("/catalog")).data,
    staleTime: Infinity,
  });
}

export function useLimits(enabled = true) {
  return useQuery({
    queryKey: ["limits"],
    queryFn: async () => (await api.get<Limits>("/me/limits")).data,
    enabled,
  });
}

export function purposeLabel(catalog: Catalog | undefined, key: string | null | undefined): string {
  if (!key) return "—";
  return catalog?.purposes.find((p) => p.key === key)?.label ?? key;
}
