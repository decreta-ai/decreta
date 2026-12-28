// The side column: one place to read. It lists the decisions, then shows the topic or the
// decision chosen, each with a way back. Shared by Decreta Cloud and decreta graph.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { isInFlight, plural } from "../people";
import type { Answers, Concept, Decision, TeamMap } from "../map-types";
import { choose, usePreferences } from "../preferences";
import { isUnfiled } from "./concepts";
import { DecisionView, type DecisionExtras } from "./DecisionView";
import { FactsLine } from "./FactsLine";
import { FilterChoices, Option, OptionsButton, isFiltering, NO_FILTER, type Filter } from "./filter";
import { matchesDecision, matchesName, type Search } from "./matching";
import { SortBar, sorted, type Sort } from "./sort";
import { countsByState, stateOfTopic, type StateOf } from "./state";

const PHONE_WIDTH = 760;
const FIRST_SHOWN = 5;

type OpenDecision = (decisionId: string) => void;

type SideColumnProps = {
  map: TeamMap;
  // The topics and decisions the filter keeps.
  kept: Concept[];
  filter: Filter;
  onFilter: (filter: Filter) => void;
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
  const [isChoosing, setIsChoosing] = useState(false);
  const preferences = usePreferences();
  const options = { sort: preferences, isChoosing, onToggleChoosing: () => setIsChoosing(!isChoosing) };
  const listsTopics = !preferences.lists_all && hasNoMap;
  const { column, rememberScroll } = useColumnFor(decision?.id ?? topic?.id ?? null);
  return (
    <aside className="side" ref={column} tabIndex={-1} aria-label="Decisions" onScroll={rememberScroll}>
      {(topic || decision) && (
        <button className="text-button back" type="button" onClick={onBack}>
          {`← ${isFromDecision ? "Back" : topic && decision ? topic.name : listsTopics ? "All topics" : "All decisions"}`}
        </button>
      )}
      {decision ? <DecisionView key={decision.id} decision={decision} all={decisionsIn(map.concepts)} stateOf={stateOf} extras={extras} onOpen={onOpen} />
        : topic ? <TopicView {...props} {...options} topic={topic} />
        : <AllDecisions {...props} {...options} listsTopics={listsTopics} isShowingAll={isShowingAll} onToggleAll={() => setIsShowingAll(!isShowingAll)} />}
    </aside>
  );
}

function decisionsIn(concepts: Concept[]): Decision[] {
  return concepts.flatMap((concept) => concept.decisions);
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

type OptionProps = { sort: Sort; isChoosing: boolean; onToggleChoosing: () => void };
type AllDecisionsProps = SideColumnProps & OptionProps & { listsTopics: boolean; isShowingAll: boolean; onToggleAll: () => void };

function AllDecisions(props: AllDecisionsProps) {
  const { map, kept, filter, onFilter, isChoosing, onToggleChoosing, search, shownAnswers, freshIds, stateOf, top, footer, onOpen, onOpenTopic, sort, hasNoMap, listsTopics, isShowingAll, onToggleAll } = props;
  const everything = decisionsIn(map.concepts);
  const all = sorted(decisionsIn(kept), sort);
  const rows = { freshIds, stateOf, sort, onOpen };
  return (
    <>
      <div className="search-row">
        {top}
        {everything.length > 1 && <OptionsButton isOpen={isChoosing} filter={filter} onToggle={onToggleChoosing} />}
      </div>
      {isChoosing && everything.length > 1 && (
        <div className="options">
          {hasNoMap && !search.query && <ListChoice listsTopics={listsTopics} />}
          <FilterChoices all={everything} stateOf={stateOf} filter={filter} onFilter={onFilter} />
          {(search.query || !listsTopics) && <SortBar sort={sort} />}
        </div>
      )}
      {search.query
        ? <Found all={all} topics={hasNoMap ? kept : []} search={search} answers={shownAnswers} onOpenTopic={onOpenTopic} {...rows} />
        : !all.length && everything.length ? <NothingKept onClear={isChoosing ? undefined : () => onFilter(NO_FILTER)} />
        : (
          <>
            <DecisionList label="Waiting for your review" decisions={all.filter((decision) => stateOf(decision) === "waiting")} {...rows} />
            {listsTopics
              ? <Topics concepts={kept} stateOf={stateOf} onOpenTopic={onOpenTopic} />
              : <Decisions all={all} isShowingAll={hasNoMap || isShowingAll} onToggleAll={hasNoMap ? undefined : onToggleAll} {...rows} />}
          </>
        )}
      {footer}
    </>
  );
}

// While the choices are open, they have the button themselves.
function NothingKept({ onClear }: { onClear?: () => void }) {
  return (
    <p className="hint">
      No decision fits these choices. {onClear && <button className="link-button" type="button" onClick={onClear}>Clear filters</button>}
    </p>
  );
}

function ListChoice({ listsTopics }: { listsTopics: boolean }) {
  return (
    <Option name="List">
      <div className="sort-bar" role="group" aria-label="List">
        <button className="quiet-button" type="button" aria-pressed={listsTopics} onClick={() => choose({ lists_all: false })}>Topics</button>
        <button className="quiet-button" type="button" aria-pressed={!listsTopics} onClick={() => choose({ lists_all: true })}>All decisions</button>
      </div>
    </Option>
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

// `topics` can be found by name too, where there is no map to find them on.
type FoundProps = ListProps & { topics: Concept[]; search: Search; answers: Answers | null; onOpenTopic: (topicId: string) => void };

function Found({ all, topics, search, answers, onOpenTopic, ...rows }: FoundProps) {
  const answering = (answers?.ids ?? []).map((id) => all.find((decision) => decision.id === id)).filter((found) => !!found);
  const matching = all.filter((decision) => matchesDecision(decision, search) && !answering.includes(decision));
  const named = topics.filter((topic) => matchesName(topic, search));
  const isAsking = !!answers && !answers.ids && !answers.error;
  return (
    <>
      {isAsking && <p className="hint">Asking&hellip;</p>}
      {answers?.error && <p className="hint">{answers.error}</p>}
      <DecisionList label="Answers" decisions={answering} {...rows} />
      <Topics concepts={named} stateOf={rows.stateOf} onOpenTopic={onOpenTopic} />
      <DecisionList label="Matching your words" decisions={matching} {...rows} />
      {!isAsking && !answering.length && !named.length && !matching.length && <p className="hint">Nothing matches that.</p>}
    </>
  );
}

function TopicView({ map, topic, kept, filter, onFilter, freshIds, stateOf, sort, isChoosing, onToggleChoosing, onOpen }: SideColumnProps & OptionProps & { topic: Concept }) {
  const all = sorted(kept.find((concept) => concept.id === topic.id)?.decisions ?? [], sort);
  const waiting = all.filter((decision) => stateOf(decision) === "waiting");
  const decisions = all.filter((decision) => !waiting.includes(decision));
  const rows = { freshIds, stateOf, sort, onOpen };
  // With one decision there is nothing to choose, unless a filter is hiding it.
  const hasOptions = topic.decisions.length > 1 || isFiltering(filter);
  return (
    <>
      <div>
        <div className="search-row">
          <h2 className="side-title">{topic.name}</h2>
          {hasOptions && <OptionsButton isOpen={isChoosing} filter={filter} onToggle={onToggleChoosing} />}
        </div>
        {topic.summary && <p className="summary">{topic.summary}</p>}
      </div>
      {isChoosing && hasOptions && (
        <div className="options">
          <FilterChoices all={decisionsIn(map.concepts)} stateOf={stateOf} filter={filter} onFilter={onFilter} />
          <SortBar sort={sort} />
        </div>
      )}
      {!all.length && <NothingKept onClear={isChoosing ? undefined : () => onFilter(NO_FILTER)} />}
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
              <FactsLine decision={decision} stateOf={stateOf} date={decision[sort.sort_by]} />
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
