// The page decreta graph writes: the same map Decreta Cloud shows, drawn from a snapshot of
// the decisions this machine holds, with no server behind it.
import { StrictMode, useState } from "react";
import { createRoot } from "react-dom/client";
import "./app.css";
import { Logo } from "./Logo";
import type { TeamMap } from "./map-types";
import { MapView } from "./map/MapView";
import type { Search } from "./map/matching";
import { applyPreferences } from "./preferences";
import { ThemeSwitch } from "./ThemeSwitch";

const CLOUD = "https://decreta.ai/cloud";

export type Snapshot = { project: string; written: string; map: TeamMap };

function Viewer({ snapshot }: { snapshot: Snapshot }) {
  const [typed, setTyped] = useState("");
  const search: Search = { query: typed.trim().toLowerCase(), answers: null };
  return (
    <>
      <header className="top">
        <div className="top-start">
          <Logo />
          <div className="breadcrumb">
            <span className="crumb">{snapshot.project}</span>
          </div>
        </div>
        <div className="top-end">
          <a className="post" href={CLOUD} target="_blank" rel="noreferrer" title="Share these decisions live with your team, on Decreta Cloud">Upgrade</a>
          <ThemeSwitch />
        </div>
      </header>
      <main className="map-screen">
        <MapView
          map={snapshot.map}
          search={search}
          shownAnswers={null}
          empty={<>No decisions in {snapshot.project} <em className="accent">yet</em>. Record one with decreta record.</>}
          top={
            <input
              className="search"
              type="search"
              aria-label="Search"
              placeholder="Find…"
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
            />
          }
          footer={<p className="hint">{`Written by decreta graph on ${snapshot.written}; run it again to see newer decisions.`}</p>}
        />
      </main>
    </>
  );
}

applyPreferences();
const data = document.getElementById("decreta-data")?.textContent ?? "null";
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Viewer snapshot={JSON.parse(data) as Snapshot} />
  </StrictMode>,
);
