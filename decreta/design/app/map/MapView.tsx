// The side column, the map and the open topic's panel: the whole map below the header.
// Decreta Cloud and decreta graph both draw it; Cloud adds live updates, its own panel
// extras and a footer button.
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Answers, TeamMap } from "../map-types";
import { conceptHolding } from "./concepts";
import { ConceptMap, type MapControls } from "./ConceptMap";
import { DecisionPanel, type PanelActions, type PanelExtras } from "./DecisionPanel";
import { hasDecisionByRoleShown, matchesConcept, type RoleShown, type Search } from "./matching";
import { SideColumn } from "./SideColumn";

export type MapViewProps = {
  map: TeamMap;
  search: Search;
  shownAnswers: Answers | null;
  empty: ReactNode;
  freshIds?: Set<string>;
  extras?: PanelExtras;
  footer?: ReactNode;
  // Shown at the top of the side column: the search box.
  top?: ReactNode;
  // A decision to open once the map holds it, such as one just recorded.
  awaitedId?: string | null;
  onArrived?: () => void;
};

const NOTHING_FRESH = new Set<string>();

export function MapView(props: MapViewProps) {
  const { map, search, shownAnswers, empty, freshIds = NOTHING_FRESH, extras, footer, top, awaitedId, onArrived } = props;
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [openIds, setOpenIds] = useState<Set<string>>(new Set());
  const [roleShown, setRoleShown] = useState<RoleShown>("all");
  const controls = useRef<MapControls>(null);
  const selected = map.concepts.find((concept) => concept.id === selectedId);
  const matching = map.concepts.filter((concept) => matchesConcept(concept, search) && hasDecisionByRoleShown(concept, roleShown));
  const matchingIds = new Set(matching.map((concept) => concept.id));

  function showConcept(conceptId: string) {
    controls.current?.focusOn(conceptId);
    setSelectedId(conceptId);
  }

  function openDecision(decisionId: string) {
    const concept = conceptHolding(map.concepts, decisionId);
    if (!concept) return;
    setOpenIds((open) => new Set(open).add(decisionId));
    showConcept(concept.id);
  }

  function toggle(decisionId: string) {
    setOpenIds((open) => {
      const next = new Set(open);
      if (!next.delete(decisionId)) next.add(decisionId);
      return next;
    });
  }

  useEffect(() => {
    if (!awaitedId || !conceptHolding(map.concepts, awaitedId)) return;
    openDecision(awaitedId);
    onArrived?.();
  }, [awaitedId, map]);

  const actions: PanelActions = { openDecision, showConcept, isOpen: (id) => openIds.has(id), toggle };

  return (
    <>
      <SideColumn
        map={map}
        search={search}
        shownAnswers={shownAnswers}
        roleShown={roleShown}
        onChooseRole={setRoleShown}
        onOpen={openDecision}
        isOpen={(id) => openIds.has(id) && !!selected?.decisions.some((decision) => decision.id === id)}
        selected={selected}
        footer={footer}
        top={top}
      />
      <section className="stage">
        <ConceptMap ref={controls} concepts={map.concepts} links={map.links} selectedId={selectedId} matchingIds={matchingIds} onSelect={setSelectedId} />
        {!map.concepts.length && <div className="empty">{empty}</div>}
        {selected && (
          <DecisionPanel
            concept={selected}
            concepts={map.concepts}
            links={map.links}
            search={search}
            roleShown={roleShown}
            freshIds={freshIds}
            actions={actions}
            extras={extras}
            onClose={() => setSelectedId(null)}
          />
        )}
      </section>
    </>
  );
}
