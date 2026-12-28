// The side column: one place to read. It lists the decisions, then shows the topic or the
// decision chosen, each with a way back. Shared by Decreta Cloud and decreta graph.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { isInFlight, plural } from "../people";
import type { Answers, Concept, Decision, TeamMap } from "../map-types";
import { choose, usePreferences } from "../preferences";
import { isUnfiled } from "./concepts";
import { DecisionView, type DecisionExtras } from "./DecisionView";
import { FactsLine } from "./FactsLine";
import { matchesDecision, type Search } from "./matching";
import { SortBar, sorted, type Sort } from "./sort";
import { countsByState, stateOfTopic, type StateOf } from "./state";

const PHONE_WIDTH = 760;
const FIRST_SHOWN = 5;

type OpenDecision = (decisionId: string) => void;

type SideColumnProps = {
  map: TeamMap;
  search: Search;
  shownAnswers: Answers | null;
  freshIds: Set<string>;
  stateOf: StateOf;
  topic: Concept | undefined;
  decision: Decision | undefined;
  // Whether it was opened from another decision, which going back returns to.
  isFromDecision: boolean;
  // The column then lists the topics too, in place of the map.
  hasNoMap: boolean;
  extras?: DecisionExtras;
  top?: ReactNode;
  footer?: ReactNode;
  onOpen: OpenDecision;
  onOpenTopic: (topicId: string) => void;
  onBack: () => void;
};

export function SideColumn(props: SideColumnProps) {
  const { map, topic, decision, isFromDecision, hasNoMap, stateOf, extras, onOpen, onBack } = props;
  const [isShowingAll, setIsShowingAll] = useState(false);
  const [sort, setSort] = useState<Sort>({ by: "updated", isNewestFirst: true });
  const listsTopics = !usePreferences().lists_all && hasNoMap;
  const { column, rememberScroll } = useColumnFor(decision?.id ?? topic?.id ?? null);
  return (
    <aside className="side" ref={column} tabIndex={-1} aria-label="Decisions" onScroll={rememberScroll}>
      {(topic || decision) && (
        <button className="text-button back" type="button" onClick={onBack}>
          {`← ${isFromDecision ? "Back" : topic && decision ? topic.name : listsTopics ? "All topics" : "All decisions"}`}
        </button>
      )}
      {decision ? <DecisionView key={decision.id} decision={decision} all={decisionsOn(map)} stateOf={stateOf} extras={extras} onOpen={onOpen} />
        : topic ? <TopicView {...props} topic={topic} sort={sort} onSort={setSort} />
        : <AllDecisions {...props} sort={sort} onSort={setSort} listsTopics={listsTopics} isShowingAll={isShowingAll} onToggleAll={() => setIsShowingAll(!isShowingAll)} />}
    </aside>
  );
}

function decisionsOn(map: TeamMap): Decision[] {
  return map.concepts.flatMap((concept) => concept.decisions);
}

// A topic or decision opens at its top, and going back finds the list where it was left.
function useColumnFor(openId: string | null) {
  const column = useRef<HTMLElement>(null);
  const listScroll = useRef(0);
  const pageScroll = useRef(0);
  const shownId = useRef(openId);
  useEffect(() => {
    if (shownId.current === openId) return;
    shownId.current = openId;
    const side = column.current!;
    side.scrollTop = openId ? 0 : listScroll.current;
    // The button that was pressed is gone, so the keyboard carries on from the column.
    side.focus({ preventScroll: true });
    // On a phone the whole page scrolls instead of the column.
    if (!openId) window.scrollTo(0, pageScroll.current);
    else if (window.innerWidth <= PHONE_WIDTH) side.scrollIntoView();
  }, [openId]);
  useEffect(() => {
    if (openId) return;
    function rememberPageScroll() {
      pageScroll.current = window.scrollY;
    }
    window.addEventListener("scroll", rememberPageScroll);
    return () => window.removeEventListener("scroll", rememberPageScroll);
  }, [openId]);
  function rememberScroll() {
    if (!openId) listScroll.current = column.current!.scrollTop;
  }
  return { column, rememberScroll };
}

type SortProps = { sort: Sort; onSort: (sort: Sort) => void };
type AllDecisionsProps = SideColumnProps & SortProps & { listsTopics: boolean; isShowingAll: boolean; onToggleAll: () => void };

function AllDecisions(props: AllDecisionsProps) {
  const { map, search, shownAnswers, freshIds, stateOf, top, footer, onOpen, onOpenTopic, sort, onSort, hasNoMap, listsTopics, isShowingAll, onToggleAll } = props;
  const all = sorted(decisionsOn(map), sort);
  const rows = { freshIds, stateOf, sort, onOpen };
  return (
    <>
      {top}
      {hasNoMap && !search.query && <ListChoice listsTopics={listsTopics} />}
      {all.length > 1 && (search.query || !listsTopics) && <SortBar sort={sort} onSort={onSort} />}
      {search.query
        ? <Found all={all} search={search} answers={shownAnswers} {...rows} />
        : (
          <>
            <DecisionList label="Waiting for your review" decisions={all.filter((decision) => stateOf(decision) === "waiting")} {...rows} />
            {listsTopics
              ? <Topics concepts={map.concepts} stateOf={stateOf} onOpenTopic={onOpenTopic} />
              : <Decisions all={all} isShowingAll={hasNoMap || isShowingAll} onToggleAll={hasNoMap ? undefined : onToggleAll} {...rows} />}
          </>
        )}
      {footer}
    </>
  );
}

function ListChoice({ listsTopics }: { listsTopics: boolean }) {
  return (
    <div className="sort-bar" role="group" aria-label="What to list">
      <button className="quiet-button" type="button" aria-pressed={listsTopics} onClick={() => choose({ lists_all: false })}>Topics</button>
      <button className="quiet-button" type="button" aria-pressed={!listsTopics} onClick={() => choose({ lists_all: true })}>All decisions</button>
    </div>
  );
}

type RowProps = { freshIds: Set<string>; stateOf: StateOf; sort: Sort; onOpen: OpenDecision };
type ListProps = RowProps & { all: Decision[] };

// Without `onToggleAll` there is nothing to fold away.
type DecisionsProps = ListProps & { isShowingAll: boolean; onToggleAll?: () => void };

// Each decision is listed once, so one waiting on the reader is not among the rest too.
function Decisions({ all, isShowingAll, onToggleAll, ...rows }: DecisionsProps) {
  const rest = all.filter((decision) => rows.stateOf(decision) !== "waiting");
  return (
    <>
      <DecisionList label="Decisions" decisions={isShowingAll ? rest : rest.slice(0, FIRST_SHOWN)} {...rows} />
      {onToggleAll && rest.length > FIRST_SHOWN && (
        <button className="link-button" type="button" aria-expanded={isShowingAll} onClick={onToggleAll}>
          {isShowingAll ? "Show fewer" : `Show all ${rest.length}`}
        </button>
      )}
    </>
  );
}

type TopicsProps = { concepts: Concept[]; stateOf: StateOf; onOpenTopic: (topicId: string) => void };

// In place of the map, where there is no room for it: its circles as a list, the largest first.
function Topics({ concepts, stateOf, onOpenTopic }: TopicsProps) {
  if (!concepts.length) return null;
  const topics = [...concepts].sort((a, b) => (
    Number(isUnfiled(a.id)) - Number(isUnfiled(b.id)) || b.decisions.length - a.decisions.length
  ));
  return (
    <section>
      <h3 className="label">Topics</h3>
      <ul className="decisions topics">
        {topics.map((topic) => (
          <li key={topic.id}>
            <button type="button" onClick={() => onOpenTopic(topic.id)}>
              <span className={`topic-circle is-${stateOfTopic(topic, stateOf)}`} aria-hidden="true">{topic.decisions.length}</span>
              <span className="decision-title">{topic.name}</span>
              <span className="facts-line">
                {[plural(topic.decisions.length, "decision"), ...countsByState(topic, stateOf)].join(" · ")}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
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

function TopicView({ topic, freshIds, stateOf, sort, onSort, onOpen }: SideColumnProps & SortProps & { topic: Concept }) {
  const all = sorted(topic.decisions, sort);
  const waiting = all.filter((decision) => stateOf(decision) === "waiting");
  const decisions = all.filter((decision) => !waiting.includes(decision));
  const rows = { freshIds, stateOf, sort, onOpen };
  return (
    <>
      <div>
        <h2 className="side-title">{topic.name}</h2>
        {topic.summary && <p className="summary">{topic.summary}</p>}
      </div>
      {all.length > 1 && <SortBar sort={sort} onSort={onSort} />}
      <DecisionList label="Waiting for your review" decisions={waiting} {...rows} />
      {isUnfiled(topic.id) ? (
        <>
          <DecisionList label="Not merged yet" decisions={decisions.filter((decision) => isInFlight(decision.stage))} {...rows} />
          <DecisionList label="Merged, needs a topic" decisions={decisions.filter((decision) => !isInFlight(decision.stage))} {...rows} />
        </>
      ) : <DecisionList label={waiting.length ? "Decisions" : undefined} decisions={decisions} {...rows} />}
    </>
  );
}

type DecisionListProps = RowProps & { label?: string; decisions: Decision[] };

function DecisionList({ label, decisions, freshIds, stateOf, sort, onOpen }: DecisionListProps) {
  if (!decisions.length) return null;
  return (
    <section>
      {label && <h3 className="label">{label}</h3>}
      <ul className="decisions">
        {decisions.map((decision) => (
          <li key={decision.id} className={freshIds.has(decision.id) ? "fresh" : undefined}>
            <button type="button" onClick={() => onOpen(decision.id)}>
              <span className="decision-title">{decision.title}</span>
              <FactsLine decision={decision} stateOf={stateOf} date={decision[sort.by]} />
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
