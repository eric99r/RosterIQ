import { categories, type Stat } from "./model";

const yahooStats: Record<string, Stat> = {
  "5": "field_goal_pct",
  "8": "free_throw_pct",
  "10": "three_point_field_goals_made",
  "12": "points",
  "15": "rebounds",
  "16": "assists",
  "17": "steals",
  "18": "blocks",
  "19": "turnovers",
};

export function leagueCategoryStat(key: string): Stat | undefined {
  const native = /^yahoo:(\d+)(?: \(.*\))?$/.exec(key);
  if (native) return yahooStats[native[1]];
  if (key === "ST") return "steals";
  if (key === "3PTM") return "three_point_field_goals_made";
  return categories.find(
    (category) => category.key === key || category.label === key,
  )?.key;
}
