import { useEffect, useState } from "react";
import { getJson } from "./shared/api";
import Catalog from "./features/catalog/Catalog";
import { Icon } from "./shared/SportsUI";
import NflResearch from "./features/research/NflResearch";
import NbaResearch from "./features/research/NbaResearch";
import Trends from "./features/research/Trends";
import Discovery, {
  type DiscoveryFilters,
} from "./features/discovery/Discovery";
import { comparisonLink } from "./features/discovery/comparisonLink";
import Comparison from "./features/research/Comparison";
import MyTeams from "./features/teams/MyTeams";

const pages = [
  ["discover", "Discover", "Player discovery"],
  ["teams", "Teams", "My Teams"],
  ["trends", "Trends", "Player trends"],
  ["compare", "Compare", "Compare players"],
  ["nfl", "NFL", "NFL research"],
  ["nba", "NBA", "NBA research"],
  ["catalog", "Catalog", "Player catalog"],
] as const;
const currentView = () => window.location.hash.slice(1).split("?")[0];
export default function App() {
  const [view, setView] = useState(currentView);
  const [refresh, setRefresh] = useState(0);
  const [discoveryFilters, setDiscoveryFilters] = useState<DiscoveryFilters>();
  const page =
    pages.find(
      ([id]) =>
        id === view ||
        (id === "catalog" && view === "main") ||
        (id === "trends" && (view === "trends-nfl" || view === "trends-nba")),
    ) ?? pages[0];
  const [active, , title] = page;
  const compareHref =
    active === "discover" &&
    discoveryFilters &&
    discoveryFilters.comparison.length >= 2
      ? comparisonLink(discoveryFilters)
      : "#compare";
  useEffect(() => {
    const change = () => {
      setView(currentView());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  useEffect(() => {
    document.title = title + " · RosterIQ";
  }, [title]);
  const [ready, setReady] = useState<"checking" | "online" | "offline">(
    "checking",
  );

  useEffect(() => {
    const controller = new AbortController();
    const check = () =>
      getJson<{ status: string }>("/health/ready", controller.signal)
        .then(() => setReady("online"))
        .catch(() => {
          if (!controller.signal.aborted) setReady("offline");
        });
    void check();
    const timer = setInterval(check, 30000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [refresh]);

  return (
    <>
      <a
        className="skip-link"
        href="#main"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("main")?.focus();
        }}
      >
        Skip to main content
      </a>
      <header className="app-header">
        <div className="header-inner">
          <a href="/" className="brand" aria-label="RosterIQ home">
            <img src="/favicon.svg" alt="" width="32" height="32" />
            Roster<span>IQ</span>
          </a>
          <nav aria-label="Main navigation">
            {pages.map(([id, label, name]) => (
              <a
                key={id}
                aria-label={name}
                href={
                  id === "catalog"
                    ? "#main"
                    : id === "compare"
                      ? compareHref
                      : "#" + id
                }
                aria-current={active === id ? "page" : undefined}
              >
                <Icon name={id === "teams" ? "catalog" : id} />
                {label}
              </a>
            ))}
          </nav>
          <div className="utilities">
            <span className={`connection ${ready}`} role="status">
              <i />
              {ready === "online"
                ? "Backend connected"
                : ready === "offline"
                  ? "Backend unavailable"
                  : "Checking backend"}
            </span>

            <a
              href="/docs"
              target="_blank"
              rel="noreferrer"
              aria-label="API reference"
              title="API reference"
            >
              <Icon name="docs" />
            </a>
          </div>
        </div>
      </header>
      <main id="main" tabIndex={-1}>
        {active === "catalog" && (
          <Catalog onReload={() => setRefresh((v) => v + 1)} />
        )}
        {active === "discover" && (
          <Discovery
            initialFilters={discoveryFilters}
            onFilters={setDiscoveryFilters}
          />
        )}
        {active === "teams" && <MyTeams />}
        {active === "compare" && <Comparison />}
        {active === "trends" && (
          <Trends
            key={view}
            initialSport={view === "trends-nfl" ? "NFL" : "NBA"}
          />
        )}
        {active === "nfl" && <NflResearch />}
        {active === "nba" && <NbaResearch />}
      </main>
    </>
  );
}
