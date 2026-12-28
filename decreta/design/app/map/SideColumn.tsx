// The side column: one place to read. It lists the decisions, then shows the topic or the
// decision chosen, each with a way back. Shared by Decreta Cloud and decreta graph.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { isInFlight } from "../people";
import type { Answers, Concept, Decision, TeamMap } from "../map-types";
import { isUnfiled } from "./concepts";
import { DecisionView, factsLine, type DecisionExtras } from "./DecisionView";
import { matchesDecision, type Search } from "./matching";

const PHONE_WIDTH = 760;
const LATEST_SHOWN = 5;

type OpenDecision = (decisionId: string) => void;

type SideColumnProps = {
  map: TeamMap;
  search: Search;
  shownAnswers: Answers | null;
  freshIds: Set<string>;
  topic: Concept | undefined;
  decision: Decision | undefined;
  extras?: DecisionExtras;
  top?: ReactNode;
  footer?: ReactNode;
  onOpen: OpenDecision;
  onBack: () => void;
};

export function SideColumn(props: SideColumnProps) {
  const { topic, decision, extras, onOpen, onBack } = props;
  const [isShowingAll, setIsShowingAll] = useState(false);
  const { column, rememberScroll } = useColumnFor(decision?.id ?? topic?.id ?? null);
  return (
    <aside className="side" ref={column} tabIndex={-1} aria-label="Decisions" onScroll={rememberScroll}>
      {(topic || decision) && (
        <button className="text-button back" type="button" onClick={onBack}>
          {`← ${topic && decision ? topic.name : "All decisions"}`}
        </button>
      )}
      {decision ? <DecisionView key={decision.id} decision={decision} extras={extras} onOpen={onOpen} />
        : topic ? <TopicView {...props} topic={topic} />
        : <AllDecisions {...props} isShowingAll={isShowingAll} onToggleAll={() => setIsShowingAll(!isShowingAll)} />}
    </aside>
  );
}

// A topic or decision opens at its top, and going back finds the list where it was left.
function useColumnFor(openId: string | null) {
  const column = useRef<HTMLElement>(null);
  const listScroll = useRef(0);
  const shownId = useRef(openId);
  useEffect(() => {
    if (shownId.current === openId) return;
    shownId.current = openId;
    const side = column.current!;
    side.scrollTop = openId ? 0 : listScroll.current;
    // The button that was pressed is gone, so the keyboard carries on from the column.
    side.focus({ preventScroll: true });
    // On a phone the column is below the map, so what was opened there would be out of sight.
    if (openId && window.innerWidth <= PHONE_WIDTH) side.scrollIntoView();
  }, [openId]);
  function rememberScroll() {
    if (!openId) listScroll.current = column.current!.scrollTop;
  }
  return { column, rememberScroll };
}

type AllDecisionsProps = SideColumnProps & { isShowingAll: boolean; onToggleAll: () => void };

function AllDecisions(props: AllDecisionsProps) {
  const { map, search, shownAnswers, freshIds, top, footer, onOpen, isShowingAll, onToggleAll } = props;
  const all = map.concepts.flatMap((concept) => concept.decisions)
    .sort((a, b) => Date.parse(b.updated) - Date.parse(a.updated));
  const rows = { freshIds, onOpen };
  return (
    <>
      {top}
      {search.query
        ? <Found all={all} search={search} answers={shownAnswers} {...rows} />
        : <Latest all={all} map={map} isShowingAll={isShowingAll} {...rows} />}
      {!search.query && all.length > LATEST_SHOWN && (
        <button className="link-button" type="button" aria-expanded={isShowingAll} onClick={onToggleAll}>
          {isShowingAll ? "Show fewer" : `Show all ${all.length}`}
        </button>
      )}
      {footer}
    </>
  );
}

type ListProps = { all: Decision[]; freshIds: Set<string>; onOpen: OpenDecision };

// Each decision is listed once, so one waiting on the reader is not among the latest too.
function Latest({ all, map, isShowingAll, ...rows }: ListProps & { map: TeamMap; isShowingAll: boolean }) {
  const waitingIds = new Set(map.reviews_waiting_on_you.map((waiting) => waiting.id));
  const waiting = all.filter((decision) => waitingIds.has(decision.id));
  const rest = all.filter((decision) => !waitingIds.has(decision.id));
  return (
    <>
      <DecisionList label="Waiting for your review" decisions={waiting} {...rows} />
      <DecisionList label="Latest" decisions={isShowingAll ? rest : rest.slice(0, LATEST_SHOWN)} {...rows} />
    </>
  );
}

function Found({ all, search, answers, ...rows }: ListProps & { search: Search; answers: Answers | null }) {
  const answering = (answers?.ids ?? []).map((id) => all.find((decision) => decision.id === id)).filter((found) => !!found);
  const matching = all.filter((decision) => matchesDecision(decision, search) && !answering.includes(decision));
  const isAsking = !!answers && !answers.ids && !answers.error;
  return (
    <>
      {isAsking && <p className="hint">Asking&hellip;</p>}
      {answers?.error && <p className="hint">{answers.error}</p>}
      <DecisionList label="Answers" decisions={answering} {...rows} />
      <DecisionList label="Matching your words" decisions={matching} {...rows} />
      {!isAsking && !answering.length && !matching.length && <p className="hint">No decision matches that.</p>}
    </>
  );
}

function TopicView({ topic, freshIds, onOpen }: SideColumnProps & { topic: Concept }) {
  const { decisions } = topic;
  const rows = { freshIds, onOpen };
  return (
    <>
      <div>
        <h2 className="side-title">{topic.name}</h2>
        {topic.summary && <p className="summary">{topic.summary}</p>}
      </div>
      {isUnfiled(topic.id) ? (
        <>
          <DecisionList label="Not merged yet" decisions={decisions.filter((decision) => isInFlight(decision.stage))} {...rows} />
          <DecisionList label="Merged, needs a topic" decisions={decisions.filter((decision) => !isInFlight(decision.stage))} {...rows} />
        </>
      ) : <DecisionList decisions={decisions} {...rows} />}
    </>
  );
}

type DecisionListProps = { label?: string; decisions: Decision[]; freshIds: Set<string>; onOpen: OpenDecision };

function DecisionList({ label, decisions, freshIds, onOpen }: DecisionListProps) {
  if (!decisions.length) return null;
  return (
    <section>
      {label && <h3 className="label">{label}</h3>}
      <ul className="decisions">
        {decisions.map((decision) => (
          <li key={decision.id} className={freshIds.has(decision.id) ? "fresh" : undefined}>
            <button type="button" onClick={() => onOpen(decision.id)}>
              <span className="decision-title">{decision.title}</span>
              <span className="facts-line">{factsLine(decision)}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
