// One decision: what was decided, by whom and why. Shared by Decreta Cloud and decreta graph;
// Cloud plugs in what needs its server (unlocking, reviews, comments, history, settling
// overlaps) through DecisionExtras.
import { useState, type ReactNode } from "react";
import { displayName } from "../people";
import type { Decision } from "../map-types";
import { FactsLine } from "./FactsLine";
import { LinkedDecisions, linkedTo } from "./linked";
import type { StateOf } from "./state";

export type Other = { id: string; title: string };

// Something to do or see that waits in a closed row under the decision.
export type DecisionAction = { name: string; count?: number; content: (close: () => void) => ReactNode };

export type DecisionExtras = {
  // Left out, an overlap shows a plain note.
  overlap?: (decision: Decision, other: Other) => ReactNode;
  discussion?: (decision: Decision) => ReactNode;
  actions?: (decision: Decision) => DecisionAction[];
};

type DecisionViewProps = {
  decision: Decision;
  all: Decision[];
  stateOf: StateOf;
  extras?: DecisionExtras;
  onOpen: (decisionId: string) => void;
};

export function DecisionView({ decision, all, stateOf, extras = {}, onOpen }: DecisionViewProps) {
  const links = linkedTo(decision, all);
  const actions = extras.actions?.(decision) ?? [];
  if (links.length) {
    actions.push({
      name: "Linked decisions",
      count: links.length,
      content: () => <LinkedDecisions links={links} stateOf={stateOf} onOpen={onOpen} />,
    });
  }
  actions.push({ name: "Details", content: () => <Details decision={decision} /> });
  return (
    <>
      <div>
        <h2 className="side-title">{decision.title}</h2>
        <FactsLine decision={decision} stateOf={stateOf} date={decision.updated} />
      </div>
      {decision.contradicts.map((other) => (
        <div key={other.id}>
          {extras.overlap ? extras.overlap(decision, other) : <OverlapNote other={other} onOpen={onOpen} />}
        </div>
      ))}
      <p className="decision-body"><BodyText body={decision.body || "(no text)"} all={all} onOpen={onOpen} /></p>
      {extras.discussion?.(decision)}
      <Actions actions={actions} />
    </>
  );
}

const NAMED_IN_TEXT = /\[\[([^\]]+)\]\]/;

// A decision named as [[its-id]] shows as its title, which opens it. One the reader cannot see stays as written.
function BodyText({ body, all, onOpen }: { body: string; all: Decision[]; onOpen: (decisionId: string) => void }) {
  // Splitting on a pattern with a group puts what the group matched at every odd place.
  return body.split(NAMED_IN_TEXT).map((part, index) => {
    if (index % 2 === 0) return part;
    const named = all.find((other) => other.id === part);
    if (!named) return `[[${part}]]`;
    return <button key={index} className="link-button" type="button" onClick={() => onOpen(named.id)}>{named.title}</button>;
  });
}

// One is open at a time, right under its own row, so the column stays short.
function Actions({ actions }: { actions: DecisionAction[] }) {
  const [openName, setOpenName] = useState<string | null>(null);
  return (
    <div className="folds">
      {actions.map(({ name, count, content }) => (
        <section key={name}>
          <button
            className="fold"
            type="button"
            aria-expanded={name === openName}
            onClick={() => setOpenName(name === openName ? null : name)}
          >
            {name}
            {count !== undefined && <span className="fold-count">{count}</span>}
          </button>
          {name === openName && <div className="fold-content">{content(() => setOpenName(null))}</div>}
        </section>
      ))}
    </div>
  );
}

// Decreta found the two close in meaning; where the server can settle it, Cloud replaces
// this with a note that can.
function OverlapNote({ other, onOpen }: { other: Other; onOpen: (decisionId: string) => void }) {
  return (
    <div className="clash">
      <p>
        Decreta found this is close to the decision below. Check whether they agree; if not, settle
        it by replacing one of them.
      </p>
      <button className="link-button" type="button" onClick={() => onOpen(other.id)}>{other.title}</button>
    </div>
  );
}

// The machine's side of a decision: the agent sessions that worked on it.
function AgentSessions({ ids }: { ids: string[] }) {
  return (
    <div className="agents">
      <p className="label">Claude Code sessions</p>
      <ul>
        {ids.map((id) => <li key={id} className="session">{id.slice(0, 8)}</li>)}
      </ul>
    </div>
  );
}

function Sources({ sources }: { sources: string[] }) {
  return (
    <>
      {sources.map((source, index) => (
        <span key={source}>
          {index > 0 && ", "}
          <Source source={source} />
        </span>
      ))}
    </>
  );
}

const COMMIT = /^commit:([0-9a-f]{7,40})$/i;

function Source({ source }: { source: string }) {
  const commit = source.match(COMMIT);
  if (commit) return <>commit <code>{commit[1].slice(0, 7)}</code></>;
  // Only a web address becomes a link, so a source can never run script in the page.
  if (isWebAddress(source)) return <a href={source} target="_blank" rel="noopener noreferrer">{source}</a>;
  return <>{source}</>;
}

function isWebAddress(text: string): boolean {
  try {
    return ["http:", "https:"].includes(new URL(text).protocol);
  } catch {
    return false;
  }
}

function Details({ decision }: { decision: Decision }) {
  return (
    <>
      <dl className="code-box">
        {decision.branch && <Fact name="branch">{decision.branch}</Fact>}
        {decision.contributors.length > 0 && (
          <Fact name="also changed by">{decision.contributors.map(displayName).join(", ")}</Fact>
        )}
        {decision.paths.length > 0 && <Fact name="about">{decision.paths.join(", ")}</Fact>}
        {decision.sources.length > 0 && <Fact name="sources"><Sources sources={decision.sources} /></Fact>}
        {decision.tags.length > 0 && <Fact name="tags">{decision.tags.join(", ")}</Fact>}
        <Fact name="id">{decision.id}</Fact>
      </dl>
      {decision.agent_sessions.length > 0 && <AgentSessions ids={decision.agent_sessions} />}
    </>
  );
}

function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{children}</dd>
    </div>
  );
}
