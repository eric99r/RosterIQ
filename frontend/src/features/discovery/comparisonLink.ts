import type { DiscoveryFilters } from "./Discovery";

export function comparisonLink({
  sport,
  assetType,
  comparison,
}: Pick<DiscoveryFilters, "sport" | "assetType" | "comparison">) {
  const params = new URLSearchParams({
    sport,
    asset_type: assetType,
    season_type: "REG",
    focus: "results",
  });
  for (const item of comparison) params.append("selection", item.id);
  return `#compare?${params}`;
}
