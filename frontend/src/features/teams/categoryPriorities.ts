export const categoryPriorityKey = (managedId: string) =>
  `rosteriq.categoryPriorities.${managedId}`;

export function readCategoryPriorities(managedId: string): string[] {
  try {
    const data: unknown = JSON.parse(
      localStorage.getItem(categoryPriorityKey(managedId)) ?? "[]",
    );
    return Array.isArray(data)
      ? data.filter((value): value is string => typeof value === "string")
      : [];
  } catch {
    return [];
  }
}
