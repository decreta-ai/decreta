// The side column and the map: everything below the header. Decreta Cloud and decreta graph
// both draw it; Cloud adds live updates and what needs its server.
import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import type { Answers, TeamMap } from "../map-types";
import { conceptHolding, decisionWithId } from "./concepts";
import { ConceptMap, type MapControls } from "./ConceptMap";
import type { DecisionExtras } from "./DecisionView";
import { NO_FILTER, passes } from "./filter";
import { choose, usePreferences } from "../preferences";
import { matchesConcept, type Search } from "./matching";
import { SideColumn } from "./SideColumn";
import { MapKey, statesOn } from "./state";

export type MapViewProps = {
  map: TeamMap;
  search: Search;
  shownAnswers: Answers | null;
  empty: ReactNode;
  freshIds?: Set<string>;
  extras?: DecisionExtras;
  // Shown above and below the list of decisions: the search box, then a note.
  footer?: ReactNode;
  top?: ReactNode;
  // A decision to open once the map holds it, such as one just recorded.
  awaitedId?: string | null;
  onArrived?: () => void;
};

// As in app.css, where a window this narrow has one column.
const NARROW = window.matchMedia("(max-width: 1000px)");
const NOTHING_FRESH = new Set<string>();

export function MapView(props: MapViewProps) {
  const { map, search, shownAnswers, empty, freshIds = NOTHING_FRESH, extras, footer, top, awaitedId, onArrived } = props;
  const [topicId, setTopicId] = useState<string | null>(null);
  // The decision open, last, after those it was opened from.
  const [trail, setTrail] = useState<string[]>([]);
  const controls = useRef<MapControls>(null);
  const isNarrow = useIsNarrow();
  const { hides_map: hidesMap } = usePreferences();
  // An empty map still says there is nothing yet.
  const hasNoMap = map.concepts.length > 0 && (isNarrow || hidesMap);
  const [filter, setFilter] = useState(NO_FILTER);
  const stateOf = statesOn(map);
  // Each topic with only the decisions the filter keeps, and only topics that still have some.
  const kept = map.concepts
    .map((concept) => ({ ...concept, decisions: concept.decisions.filter((each) => passes(each, filter, stateOf)) }))
    .filter((concept) => concept.decisions.length > 0);
  const topic = map.concepts.find((concept) => concept.id === topicId);
  const decision = trail.length ? decisionWithId(map.concepts, trail[trail.length - 1]) : undefined;
  const selectedId = decision ? conceptHolding(map.concepts, decision.id)!.id : topic?.id ?? null;
  const matchingIds = new Set(kept.filter((concept) => matchesConcept(concept, search)).map((concept) => concept.id));

  function openTopic(id: string | null) {
    setTopicId(id);
    setTrail([]);
  }

  // Going back leads to the topic only when the decision was opened from it.
  function openDecision(id: string) {
    const holding = conceptHolding(map.concepts, id);
    if (!holding) return;
    if (!decision && holding.id !== topicId) setTopicId(null);
    setTrail(decision ? [...trail, id] : [id]);
    controls.current?.show(holding.id);
  }

  // What left the map is closed for good, so its return does not take the reader away from the list.
  useEffect(() => {
    if (!topic) setTopicId(null);
    setTrail(trail.filter((id) => decisionWithId(map.concepts, id)));
  }, [map]);

  useEffect(() => {
    if (!awaitedId || !conceptHolding(map.concepts, awaitedId)) return;
    openDecision(awaitedId);
    onArrived?.();
  }, [awaitedId, map]);

  return (
    <>
      <SideColumn
        map={map}
        kept={kept}
        filter={filter}
        onFilter={setFilter}
        search={search}
        shownAnswers={shownAnswers}
        freshIds={freshIds}
        stateOf={stateOf}
        topic={topic}
        decision={decision}
        isFromDecision={trail.length > 1}
        hasNoMap={hasNoMap}
        extras={extras}
        top={top}
        footer={footer}
        onOpen={openDecision}
        onOpenTopic={openTopic}
        onBack={() => (decision ? setTrail(trail.slice(0, -1)) : setTopicId(null))}
      />
      <section className={hasNoMap ? "stage is-hidden" : "stage"}>
        <ConceptMap
          ref={controls}
          concepts={map.concepts}
          links={map.links}
          stateOf={stateOf}
          selectedId={selectedId}
          matchingIds={matchingIds}
          onSelect={openTopic}
          mapKey={(
            <MapKey
              concepts={map.concepts}
              stateOf={stateOf}
              chosen={filter.states}
              onChoose={(states) => setFilter({ ...filter, states })}
            />
          )}
        />
        {!map.concepts.length && <div className="empty"><p>{empty}</p></div>}
      </section>
      {map.concepts.length > 0 && !isNarrow && (
        <MapSwitch hidesMap={hidesMap} />
      )}
    </>
  );
}

// An eye to show the map, and one with a line through it to hide it.
function MapSwitch({ hidesMap }: { hidesMap: boolean }) {
  const label = hidesMap ? "Show map" : "Hide map";
  return (
    <button className="icon-button map-switch" type="button" aria-label={label} title={label} onClick={() => choose({ hides_map: !hidesMap })}>
      <svg className="map-sign" viewBox="0 0 16 16" aria-hidden="true">
        <path d="M1 8c3.5-6 10.5-6 14 0c-3.5 6-10.5 6-14 0z" />
        <circle cx="8" cy="8" r="2" />
        {!hidesMap && <path d="M2.5 13.5l11-11" />}
      </svg>
    </button>
  );
}

function useIsNarrow(): boolean {
  return useSyncExternalStore(
    (onChange) => {
      NARROW.addEventListener("change", onChange);
      return () => NARROW.removeEventListener("change", onChange);
    },
    () => NARROW.matches,
  );
}
