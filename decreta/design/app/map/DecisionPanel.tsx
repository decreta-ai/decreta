// The panel: a topic's decisions, who made them and why. Shared by Decreta Cloud and
// decreta graph; Cloud plugs in what needs its server (unlocking, history, reviews,
// comments, settling overlaps) through PanelExtras.
import type { ReactNode } from "react";
import { Avatar, displayName, initialsOf, plural, ROLE_NAMES, RoleChip, StageChip } from "../people";
import type { Concept, Decision, Link } from "../map-types";
import { linksTouching, otherEnd, reasonsText } from "./concepts";
import { isByRoleShown, matchesDecision, type RoleShown, type Search } from "./matching";

export type PanelActions = {
  openDecision: (decisionId: string) => void;
  showConcept: (conceptId: string) => void;
  isOpen: (decisionId: string) => boolean;
  toggle: (decisionId: string) => void;
};

export type Other = { id: string; title: string };

// Each returns what to show for one decision; left out, the panel shows nothing there, or
// for an overlap a plain note.
export type PanelExtras = {
  overlap?: (decision: Decision, other: Other) => ReactNode;
  afterAuthor?: (decision: Decision) => ReactNode;
  end?: (decision: Decision) => ReactNode;
};

type DecisionPanelProps = {
  concept: Concept;
  concepts: Concept[];
  links: Link[];
  search: Search;
  roleShown: RoleShown;
  freshIds: Set<string>;
  actions: PanelActions;
  extras?: PanelExtras;
  onClose: () => void;
};

export function DecisionPanel(props: DecisionPanelProps) {
  const { concept, search, roleShown, freshIds, actions, extras = {}, onClose } = props;
  const shown = concept.decisions.filter((decision) => matchesDecision(decision, search));
  return (
    <aside className="panel">
      <button className="icon-button close" type="button" aria-label="Close" onClick={onClose}>&times;</button>
      <p className="label">Topic</p>
      <h2>{concept.name}</h2>
      {concept.summary && <p className="summary">{concept.summary}</p>}
      <h3>{plural(shown.length, "decision")}</h3>
      <ul className="decisions">
        {shown.map((decision) => (
          <DecisionCard
            key={decision.id}
            decision={decision}
            isFresh={freshIds.has(decision.id)}
            isShown={isByRoleShown(decision.author, roleShown)}
            actions={actions}
            extras={extras}
          />
        ))}
      </ul>
      <LinkedConcepts {...props} />
    </aside>
  );
}

function LinkedConcepts({ concept, concepts, links, actions }: DecisionPanelProps) {
  const near = linksTouching(concept.id, links).sort((a, b) => b.weight - a.weight);
  if (!near.length) return null;
  const nameOf = new Map(concepts.map((each) => [each.id, each.name]));
  return (
    <>
      <h3>Linked concepts</h3>
      <ul className="decisions">
        {near.map((link) => {
          const other = otherEnd(link, concept.id);
          return (
            <li className="decision" key={other}>
              <button type="button" onClick={() => actions.showConcept(other)}>
                <div className="decision-title">{nameOf.get(other)}</div>
                <div className="decision-meta">{reasonsText(link)}</div>
              </button>
            </li>
          );
        })}
      </ul>
    </>
  );
}

type DecisionCardProps = {
  decision: Decision; isFresh: boolean; isShown: boolean; actions: PanelActions; extras: PanelExtras;
};

function DecisionCard({ decision, isFresh, isShown, actions, extras }: DecisionCardProps) {
  const isReplaced = decision.labels.includes("replaced");
  const classes = [
    "decision", isReplaced && "replaced", decision.is_decree && "decree", isFresh && "flash", !isShown && "other-role",
  ];
  return (
    <li className={classes.filter(Boolean).join(" ")}>
      <button type="button" onClick={() => actions.toggle(decision.id)} aria-expanded={actions.isOpen(decision.id)}>
        <div className="decision-title">{decision.title}</div>
        <div className="decision-meta">
          <Avatar person={decision.author} isSmall />
          <span>{displayName(decision.author)}</span>
          <RoleChip role={decision.author.role} />
          {isReplaced ? <span className="chip replaced">replaced</span> : <StageChip stage={decision.stage} />}
          {decision.is_decree && <span className="chip decree">decree</span>}
          {decision.contradicts.length > 0 && <span className="chip contradicts">may overlap</span>}
          <span>{decision.date}</span>
          {decision.comments.length > 0 && (
            <span className="comment-count">{plural(decision.comments.length, "comment")}</span>
          )}
        </div>
      </button>
      {actions.isOpen(decision.id) && <DecisionDetail decision={decision} actions={actions} extras={extras} />}
    </li>
  );
}

type DetailProps = { decision: Decision; actions: PanelActions; extras: PanelExtras };

function DecisionDetail({ decision, actions, extras }: DetailProps) {
  return (
    <div className="decision-detail">
      {decision.is_decree && <p className="decree-label">Decree · locked</p>}
      {decision.contradicts.map((other) => (
        <div key={other.id}>
          {extras.overlap ? extras.overlap(decision, other) : <OverlapNote other={other} actions={actions} />}
        </div>
      ))}
      <p className="decision-body">{decision.body || "(no text)"}</p>
      <DecidedBy decision={decision} />
      {extras.afterAuthor?.(decision)}
      <Details decision={decision} />
      {extras.end?.(decision)}
    </div>
  );
}

// Decreta found the two close in meaning; where the server can settle it, Cloud replaces
// this with a note that can.
function OverlapNote({ other, actions }: { other: Other; actions: PanelActions }) {
  return (
    <div className="clash">
      <p>
        Decreta found this is close to{" "}
        <button type="button" onClick={() => actions.openDecision(other.id)}>{other.title}</button>
        . Check whether they agree; if not, settle it by replacing one of them.
      </p>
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

// The person's side: who decided it, on a Sand square as on the product page of the brand.
function DecidedBy({ decision }: { decision: Decision }) {
  const { author } = decision;
  const role = author.role ? ` · ${ROLE_NAMES[author.role]}` : "";
  return (
    <div className="decided-by">
      <div className="person-square" aria-hidden="true">
        <span>{initialsOf(author) || "?"}</span>
        <span className="person-square-label">{decision.stage === "current" ? "decided" : "in flight"}</span>
      </div>
      <p>
        <strong>{displayName(author)}</strong>
        <span className="muted">{`${decision.date}${role}`}</span>
      </p>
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

// Files, sessions and ids matter to agents more than to people reading the map, so they
// wait behind one click.
function Details({ decision }: { decision: Decision }) {
  return (
    <details className="decision-more">
      <summary>Details</summary>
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
    </details>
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
