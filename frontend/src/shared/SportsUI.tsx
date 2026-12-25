import { useState } from "react";
const paths = {
  catalog:
    "M16 20v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2M9 10a4 4 0 1 0 0-8 4 4 0 1 0 0 8M16 3a4 4 0 0 1 0 7M18 13a5 5 0 0 1 4 5v2",
  discover:
    "M12 22a10 10 0 1 0 0-20 10 10 0 1 0 0 20Zm4-14-2.3 5.7L8 16l2.3-5.7Z",
  compare: "M5 4v16m14-16v16M2 8h6v5H2zm14 3h6v5h-6zM12 2v20",
  trends: "m2 18 7-7 4 4 9-10m-7 0h7v7",
  nfl: "M3 21C0 10 10 0 21 3c3 11-7 21-18 18ZM3 14l7 7m4-18 7 7M9 15l6-6m-5 1 4 4m-6-2 4 4m0-8 4 4",
  nba: "M12 22a10 10 0 1 0 0-20 10 10 0 1 0 0 20ZM2 12h20M12 2v20M5 5q8 7 0 14M19 5q-8 7 0 14",
  docs: "m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16",
  search: "M10.5 18.5a8 8 0 1 0 0-16 8 8 0 1 0 0 16Zm6-2 5 5",
  refresh:
    "M21 4v6h-6M3 20v-6h6M3 10a9.3 9.3 0 0 1 18 0M21 14a9.3 9.3 0 0 1-18 0",
  filters:
    "M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 0-4 0 2 2 0 0 0 4 0Zm6 10a2 2 0 1 0-4 0 2 2 0 0 0 4 0Z",
};
export function Icon({ name }: { name: keyof typeof paths }) {
  return (
    <svg
      aria-hidden="true"
      className="icon"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}

export function Position({ value }: { value?: string | null }) {
  return (
    <span
      className="position"
      data-position={value?.split("/")[0]}
      title={
        value === "FB" ? "Fullback · included with RB" : (value ?? undefined)
      }
    >
      {value || "—"}
    </span>
  );
}

export function PlayerButton({
  name,
  rank,
  team,
  position,
  onClick,
}: {
  name: string;
  rank?: number;
  team?: string | null;
  position?: string | null;
  onClick: () => void;
}) {
  return (
    <button
      className="player-name player-line"
      aria-label={name}
      onClick={onClick}
    >
      <Position value={position} />
      <span>
        {name}
        <small>
          {rank && <b className="player-rank">#{rank} · </b>}
          {team || "Team unknown"}
          {position === "FB" ? " · Fullback" : ""}
        </small>
      </span>
    </button>
  );
}

// The same controls are always visible on wider screens.
export function MobileFilters({
  active,
  children,
}: {
  active: boolean;
  children: React.ReactNode;
}) {
  const [expanded, setExpanded] = useState(false);
  return (
    <div className="mobile-filters">
      <button
        className="button"
        aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}
      >
        <Icon name="filters" />
        {expanded ? "Fewer filters" : "More filters"}
        {active && " · Active"}
      </button>
      <div className="optional-controls">{children}</div>
    </div>
  );
}
