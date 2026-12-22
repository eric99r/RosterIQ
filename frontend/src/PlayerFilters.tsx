import { useId } from "react";
import type { Sport } from "./api";

const teams = {
  NFL: "ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LA LAC LV MIA MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WAS",
  NBA: "ATL BKN BOS CHA CHI CLE DAL DEN DET GS HOU IND LAC LAL MEM MIA MIL MIN NO NY OKC ORL PHI PHX POR SA SAC TOR UTAH WSH",
};

export function TeamInput({
  sport,
  value,
  onChange,
}: {
  sport: Sport;
  value: string;
  onChange: (value: string) => void;
}) {
  const id = useId();
  return (
    <>
      <input
        list={id}
        placeholder={sport === "NFL" ? "e.g. KC" : "e.g. BOS"}
        autoComplete="off"
        value={value}
        maxLength={10}
        onChange={(e) => onChange(e.target.value.trim().toUpperCase())}
      />
      <datalist id={id}>
        {teams[sport].split(" ").map((code) => (
          <option key={code} value={code} />
        ))}
      </datalist>
    </>
  );
}

const nbaPositions = {
  PG: "Point guard",
  SG: "Shooting guard",
  SF: "Small forward",
  PF: "Power forward",
  C: "Center",
  G: "All guards",
  F: "All forwards",
};
export function PositionOptions({ sport }: { sport: Sport }) {
  if (sport === "NBA")
    return (
      <>
        {Object.entries(nbaPositions).map(([key, label]) => (
          <option value={key} key={key}>
            {key} · {label}
          </option>
        ))}
      </>
    );
  return (
    <>
      {["QB", "RB", "WR", "TE", "K", "D/ST"].map((p) => (
        <option value={p} key={p}>
          {p === "RB" ? "RB · includes FB" : p}
        </option>
      ))}
    </>
  );
}

export function DateRange({
  from,
  through,
  onChange,
  latest,
  game = false,
}: {
  from: string;
  through: string;
  onChange: (from: string, through: string) => void;
  latest?: string | null;
  game?: boolean;
}) {
  const open = (input: HTMLInputElement) => {
    // Embedded browsers can disallow showPicker. Keep the native input usable.
    try {
      input.showPicker?.();
    } catch {
      return;
    }
  };
  return (
    <>
      <label>
        {game ? "Game date from" : "From date"}
        <input
          type="date"
          value={from}
          onClick={(e) => open(e.currentTarget)}
          onChange={(e) => onChange(e.target.value, through)}
        />
      </label>
      <label>
        {game ? "Game date through" : "Through date"}
        <input
          type="date"
          value={through}
          onClick={(e) => open(e.currentTarget)}
          onChange={(e) => onChange(from, e.target.value)}
        />
      </label>
      {latest && (
        <label>
          Quick dates
          <select
            value=""
            onChange={(e) => {
              const start = new Date(latest + "T00:00:00Z");
              start.setUTCDate(start.getUTCDate() + 1 - Number(e.target.value));
              onChange(start.toISOString().slice(0, 10), latest);
            }}
          >
            <option value="" disabled>
              Through {latest}
            </option>
            {[7, 14, 30].map((n) => (
              <option value={n} key={n}>
                Last {n} days
              </option>
            ))}
          </select>
        </label>
      )}
      {(from || through) && (
        <button
          type="button"
          className="button"
          onClick={() => onChange("", "")}
        >
          Clear dates
        </button>
      )}
    </>
  );
}
