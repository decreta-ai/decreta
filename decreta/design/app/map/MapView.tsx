// The side column and the map: everything below the header. Decreta Cloud and decreta graph
// both draw it; Cloud adds live updates and what needs its server.
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Answers, TeamMap } from "../map-types";
import { conceptHolding, decisionWithId } from "./concepts";
import { ConceptMap, type MapControls } from "./ConceptMap";
import type { DecisionExtras } from "./DecisionView";
import { matchesConcept, type Search } from "./matching";
import { SideColumn } from "./SideColumn";
import { statesOn } from "./state";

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

const NOTHING_FRESH = new Set<string>();

export function MapView(props: MapViewProps) {
  const { map, search, shownAnswers, empty, freshIds = NOTHING_FRESH, extras, footer, top, awaitedId, onArrived } = props;
  const [topicId, setTopicId] = useState<string | null>(null);
  // The decision open, last, after those it was opened from.
  const [trail, setTrail] = useState<string[]>([]);
  const controls = useRef<MapControls>(null);
  const stateOf = statesOn(map);
  const topic = map.concepts.find((concept) => concept.id === topicId);
  const decision = trail.length ? decisionWithId(map.concepts, trail[trail.length - 1]) : undefined;
  const selectedId = decision ? conceptHolding(map.concepts, decision.id)!.id : topic?.id ?? null;
  const matchingIds = new Set(map.concepts.filter((concept) => matchesConcept(concept, search)).map((concept) => concept.id));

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
        search={search}
        shownAnswers={shownAnswers}
        freshIds={freshIds}
        stateOf={stateOf}
        topic={topic}
        decision={decision}
        isFromDecision={trail.length > 1}
        extras={extras}
        top={top}
        footer={footer}
        onOpen={openDecision}
        onOpenTopic={openTopic}
        onBack={() => (decision ? setTrail(trail.slice(0, -1)) : setTopicId(null))}
      />
      <section className="stage">
        <ConceptMap ref={controls} concepts={map.concepts} links={map.links} stateOf={stateOf} selectedId={selectedId} matchingIds={matchingIds} onSelect={openTopic} />
        {!map.concepts.length && <div className="empty">{empty}</div>}
      </section>
    </>
  );
}
