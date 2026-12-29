// The map: one circle per concept, a line where their decisions link. React draws the
// shapes; their positions move every frame, so those are written straight to the elements.
import { useEffect, useImperativeHandle, useLayoutEffect, useRef, useState, type PointerEvent, type ReactNode, type Ref } from "react";
import { plural } from "../people";
import type { Concept, Link } from "../map-types";
import { linksTouching, reasonsText } from "./concepts";
import { dragTo, endDrag, startDrag } from "./give-way";
import { advance, emptySimulation, placeConcepts, radiusOf, reheat, settle, type Node } from "./layout";
import { stateName, stateOfTopic, type StateOf } from "./state";
import { betweenViews, fittedView, isInView, transformOf, viewCentredOn, zoomedView, type View } from "./view";

// Moves the map only when the topic is out of view.
export type MapControls = { show: (conceptId: string) => void };

type ConceptMapProps = {
  concepts: Concept[];
  links: Link[];
  stateOf: StateOf;
  selectedId: string | null;
  matchingIds: Set<string>;
  onSelect: (conceptId: string | null) => void;
  // The key to its colours, which lies over it.
  mapKey: ReactNode;
  ref: Ref<MapControls>;
};

// A press that moves only a few pixels is still a click.
const CLICK_SLOP = 4;
const WHEEL_ZOOM = 1.1;
const BUTTON_ZOOM = 1.4;
const GLIDE_MS = 350;

type Press = { startX: number; startY: number; offsetX: number; offsetY: number; draggedId: string | null };

function keyOf(link: Link): string {
  return `${link.from} ${link.to}`;
}

function nearIds(focusId: string | null, links: Link[]): Set<string> {
  if (!focusId) return new Set();
  return new Set([focusId, ...linksTouching(focusId, links).flatMap((link) => [link.from, link.to])]);
}

export function ConceptMap({ concepts, links, stateOf, selectedId, matchingIds, onSelect, mapKey, ref }: ConceptMapProps) {
  const svg = useRef<SVGSVGElement>(null);
  const viewport = useRef<SVGGElement>(null);
  const simulation = useRef(emptySimulation());
  const view = useRef<View>({ scale: 1, x: 0, y: 0 });
  // Where the map is gliding to, if it is.
  const goal = useRef<View | null>(null);
  const conceptElements = useRef(new Map<string, SVGGElement>());
  const linkElements = useRef(new Map<string, SVGLineElement>());
  const press = useRef<Press | null>(null);
  const wasDrag = useRef(false);
  const [hoveredId, setHoveredId] = useState<string | null>(null);

  function measure() {
    simulation.current.width = svg.current?.clientWidth || 800;
    simulation.current.height = svg.current?.clientHeight || 600;
  }

  function zoomBy(factor: number) {
    measure();
    const { width, height } = simulation.current;
    glideTo(zoomedView(goal.current ?? view.current, width / 2, height / 2, factor));
  }

  function wholeMap(): View {
    measure();
    const { nodes, width, height } = simulation.current;
    return fittedView(nodes, width, height);
  }

  // Anything else that moves the map ends the glide, so it never pulls against a hand.
  function glideTo(next: View) {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return showView(next);
    const from = view.current;
    const start = performance.now();
    goal.current = next;
    requestAnimationFrame(function step(now) {
      if (goal.current !== next) return;
      const progress = Math.min(Math.max(now - start, 0) / GLIDE_MS, 1);
      if (progress === 1) return showView(next);
      drawView(betweenViews(from, next, progress));
      requestAnimationFrame(step);
    });
  }

  function showView(next: View) {
    goal.current = null;
    drawView(next);
  }

  function drawView(next: View) {
    view.current = next;
    viewport.current?.setAttribute("transform", transformOf(next));
  }

  function paint() {
    const { nodes, byId } = simulation.current;
    for (const node of nodes) {
      conceptElements.current.get(node.id)?.setAttribute("transform", `translate(${node.x},${node.y})`);
    }
    for (const link of simulation.current.links) {
      const line = linkElements.current.get(keyOf(link));
      const from = byId.get(link.from), to = byId.get(link.to);
      if (!line || !from || !to) continue;
      line.setAttribute("x1", String(from.x));
      line.setAttribute("y1", String(from.y));
      line.setAttribute("x2", String(to.x));
      line.setAttribute("y2", String(to.y));
    }
  }

  useLayoutEffect(() => {
    const current = simulation.current;
    const isFirstDraw = current.nodes.length === 0;
    measure();
    placeConcepts(current, concepts, links);
    if (isFirstDraw && current.nodes.length) {
      settle(current);
      showView(wholeMap());
    }
    paint();
  }, [concepts, links]);

  useEffect(() => {
    let frame = requestAnimationFrame(function step() {
      if (advance(simulation.current)) paint();
      frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, []);

  useEffect(() => {
    const canvas = svg.current!;
    // Looked up each time, as a refresh of the map in the middle of a drag makes it anew.
    function draggedNode(): Node | undefined {
      return simulation.current.byId.get(press.current?.draggedId ?? "");
    }
    function follow(event: globalThis.PointerEvent) {
      const current = press.current;
      if (!current) return;
      const dragged = draggedNode();
      const moved = Math.abs(event.clientX - current.startX) + Math.abs(event.clientY - current.startY);
      if (!wasDrag.current && moved > CLICK_SLOP) {
        wasDrag.current = true;
        if (dragged) startDrag(simulation.current.nodes, dragged);
      }
      if (dragged) {
        if (wasDrag.current) drag(dragged, event);
      } else {
        showView({ ...view.current, x: event.clientX - current.offsetX, y: event.clientY - current.offsetY });
      }
    }
    function drag(node: Node, event: globalThis.PointerEvent) {
      const rect = canvas.getBoundingClientRect();
      node.isPinned = true;
      dragTo(node, {
        x: (event.clientX - rect.left - view.current.x) / view.current.scale,
        y: (event.clientY - rect.top - view.current.y) / view.current.scale,
      });
      simulation.current.warmth = 1;
    }
    function release() {
      const dragged = draggedNode();
      if (dragged && wasDrag.current) {
        // It may be let go before the next frame has kept it clear of the rest.
        advance(simulation.current);
        endDrag(dragged);
        paint();
      }
      press.current = null;
    }
    function zoom(event: WheelEvent) {
      event.preventDefault();
      const rect = canvas.getBoundingClientRect();
      showView(zoomedView(view.current, event.clientX - rect.left, event.clientY - rect.top, event.deltaY < 0 ? WHEEL_ZOOM : 1 / WHEEL_ZOOM));
    }
    window.addEventListener("pointermove", follow);
    window.addEventListener("pointerup", release);
    canvas.addEventListener("wheel", zoom, { passive: false });
    return () => {
      window.removeEventListener("pointermove", follow);
      window.removeEventListener("pointerup", release);
      canvas.removeEventListener("wheel", zoom);
    };
  }, []);

  // The map fits itself to the window again when that changes size. In a narrow one it is hidden.
  useEffect(() => {
    const canvas = svg.current!;
    const observer = new ResizeObserver(() => {
      if (canvas.clientWidth && simulation.current.nodes.length) showView(wholeMap());
    });
    observer.observe(canvas);
    return () => observer.disconnect();
  }, []);

  useImperativeHandle(ref, () => ({
    show(conceptId: string) {
      const node = simulation.current.byId.get(conceptId);
      if (!node) return;
      measure();
      const { width, height } = simulation.current;
      if (!isInView(node, view.current, width, height)) glideTo(viewCentredOn(node, view.current, width, height));
    },
  }), []);

  function startPress(event: PointerEvent, draggedId: string | null) {
    goal.current = null;
    press.current = {
      startX: event.clientX,
      startY: event.clientY,
      offsetX: event.clientX - view.current.x,
      offsetY: event.clientY - view.current.y,
      draggedId,
    };
    wasDrag.current = false;
  }

  function unpin(conceptId: string) {
    const node = simulation.current.byId.get(conceptId);
    if (node) node.isPinned = false;
    reheat(simulation.current);
  }

  const isSelectedShown = concepts.some((concept) => concept.id === selectedId);
  const focusId = hoveredId ?? (isSelectedShown ? selectedId : null);
  const near = nearIds(focusId, links);
  const nameOf = new Map(concepts.map((concept) => [concept.id, concept.name]));

  return (
    <div className="map-area">
      <svg
        ref={svg}
        className={focusId ? "canvas focusing" : "canvas"}
        aria-label="Map of the team's decisions"
        onPointerDown={(event) => startPress(event, null)}
        onClick={() => { if (!wasDrag.current && selectedId) onSelect(null); }}
      >
        <g ref={viewport}>
          {links.map((link) => (
            <line
              key={keyOf(link)}
              ref={(line) => {
                if (line) linkElements.current.set(keyOf(link), line);
                return () => { linkElements.current.delete(keyOf(link)); };
              }}
              className={[
                "link", (link.from === focusId || link.to === focusId) && "near",
                !(matchingIds.has(link.from) && matchingIds.has(link.to)) && "dim",
              ].filter(Boolean).join(" ")}
              strokeWidth={Math.min(1 + link.weight * 0.5, 4)}
            >
              <title>{`${nameOf.get(link.from)} and ${nameOf.get(link.to)}: ${reasonsText(link)}`}</title>
            </line>
          ))}
          {concepts.map((concept) => {
            const radius = radiusOf(concept);
            const hasDecree = concept.decisions.some((decision) => decision.is_decree);
            const state = stateOfTopic(concept, stateOf);
            const classes = [
              "concept", `is-${state}`, near.has(concept.id) && "near", !matchingIds.has(concept.id) && "dim",
              concept.id === selectedId && "selected",
            ];
            return (
              <g
                key={concept.id}
                ref={(group) => {
                  if (group) conceptElements.current.set(concept.id, group);
                  return () => { conceptElements.current.delete(concept.id); };
                }}
                className={classes.filter(Boolean).join(" ")}
                role="button"
                tabIndex={0}
                aria-label={`${concept.name}, ${plural(concept.decisions.length, "decision")}, ${stateName(state)}`}
                onKeyDown={(event) => {
                  if (event.key !== "Enter" && event.key !== " ") return;
                  event.preventDefault();
                  onSelect(concept.id);
                }}
                onPointerDown={(event) => {
                  event.stopPropagation();
                  startPress(event, concept.id);
                }}
                onDoubleClick={(event) => { event.stopPropagation(); unpin(concept.id); }}
                onClick={(event) => { event.stopPropagation(); if (!wasDrag.current) onSelect(concept.id); }}
                onPointerEnter={() => setHoveredId(concept.id)}
                onPointerLeave={() => setHoveredId(null)}
              >
                <circle className="concept-ground" r={radius} />
                <circle className="concept-circle" r={radius} />
                {hasDecree && state !== "locked" && <circle className="decree-dot" cx={radius * Math.SQRT1_2} cy={-radius * Math.SQRT1_2} r={5} />}
                <text className="concept-count">{concept.decisions.length}</text>
                <Label className="concept-name" y={radius + 26} text={concept.name} />
              </g>
            );
          })}
        </g>
      </svg>
      {concepts.length > 0 && mapKey}
      {concepts.length > 0 && (
        <div className="map-controls">
          <MapButton label="Zoom in" onClick={() => zoomBy(BUTTON_ZOOM)}>+</MapButton>
          <MapButton label="Zoom out" onClick={() => zoomBy(1 / BUTTON_ZOOM)}>&minus;</MapButton>
          <MapButton label="Recentre the map" onClick={() => glideTo(wholeMap())}><RecentreSign /></MapButton>
        </div>
      )}
    </div>
  );
}

function MapButton({ label, onClick, children }: { label: string; onClick: () => void; children: ReactNode }) {
  return <button className="icon-button" type="button" aria-label={label} title={label} onClick={onClick}>{children}</button>;
}

// The corners of a frame around a dot.
function RecentreSign() {
  return (
    <svg className="map-sign" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M1 5V1h4M11 1h4v4M15 11v4h-4M5 15H1v-4" />
      <circle cx="8" cy="8" r="2" />
    </svg>
  );
}

// Safari paints a text's outline letter by letter, so with `paint-order` each letter's outline
// cuts into the one before it. The outline is a text of its own, behind the letters.
function Label({ className, y, text }: { className: string; y: number; text: string }) {
  return (
    <>
      <text className={`${className} label-outline`} y={y} aria-hidden="true">{text}</text>
      <text className={className} y={y}>{text}</text>
    </>
  );
}
