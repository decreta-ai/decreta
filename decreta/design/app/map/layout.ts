// The force layout, as in decreta graph: concepts push each other apart, links pull their
// ends together, and a weak pull to the middle keeps the map from drifting off. The forces
// move each concept's own place, its home, and its circle follows.
import type { Concept, Link } from "../map-types";
import { moveCircles, type Circle } from "./give-way";

const REPULSION = 26000;
const PULL = 0.015;
const LINK_LENGTH = 220;
const CENTER = 0.008;
const DAMPING = 0.8;
const ALPHA_DECAY = 0.985;
const SETTLED_ALPHA = 0.01;

export type Node = Circle & {
  id: string;
  vx: number;
  vy: number;
  isPinned: boolean;
};

export type Simulation = {
  nodes: Node[];
  byId: Map<string, Node>;
  links: Link[];
  alpha: number;
  // How strongly the circles still go home: 0 once they are at rest.
  warmth: number;
  width: number;
  height: number;
};

export function radiusOf(concept: Concept): number {
  return 16 + 7 * Math.sqrt(concept.decisions.length);
}

export function emptySimulation(): Simulation {
  return { nodes: [], byId: new Map(), links: [], alpha: 1, warmth: 1, width: 800, height: 600 };
}

// Concepts the map already showed keep their place, so a refresh does not reshuffle it.
export function placeConcepts(simulation: Simulation, concepts: Concept[], links: Link[]): void {
  const isFirstDraw = simulation.nodes.length === 0;
  const nodes = concepts.map((concept, index) => {
    const known = simulation.byId.get(concept.id);
    const angle = (2 * Math.PI * index) / concepts.length;
    const start = {
      x: simulation.width / 2 + Math.cos(angle) * 250,
      y: simulation.height / 2 + Math.sin(angle) * 200,
    };
    return {
      id: concept.id,
      x: known ? known.x : start.x,
      y: known ? known.y : start.y,
      home: known ? known.home : start,
      dragOrder: known ? known.dragOrder : 0,
      vx: 0,
      vy: 0,
      radius: radiusOf(concept),
      isPinned: known ? known.isPinned : false,
    };
  });
  simulation.nodes = nodes;
  simulation.byId = new Map(nodes.map((node) => [node.id, node]));
  simulation.links = links;
  simulation.alpha = isFirstDraw ? 1 : Math.max(simulation.alpha, 0.3);
}

export function settle(simulation: Simulation): void {
  while (simulation.alpha > SETTLED_ALPHA) tick(simulation);
  for (const node of simulation.nodes) Object.assign(node, node.home);
  moveCircles(simulation.nodes, 1);
}

// Moves the map by one frame, unless it is at rest, and says whether it did.
export function advance(simulation: Simulation): boolean {
  const isSettling = simulation.alpha > SETTLED_ALPHA;
  if (!isSettling && !simulation.warmth) return false;
  if (isSettling) tick(simulation);
  simulation.warmth = moveCircles(simulation.nodes, isSettling ? 1 : simulation.warmth);
  return true;
}

export function reheat(simulation: Simulation): void {
  simulation.alpha = Math.max(simulation.alpha, 0.2);
}

function push(a: Node, b: Node, forceX: number, forceY: number): void {
  if (!a.isPinned) { a.vx += forceX; a.vy += forceY; }
  if (!b.isPinned) { b.vx -= forceX; b.vy -= forceY; }
}

function pushApart(simulation: Simulation): void {
  const { nodes, alpha } = simulation;
  for (let i = 0; i < nodes.length; i++) {
    for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j];
      const dx = a.home.x - b.home.x, dy = a.home.y - b.home.y;
      const distanceSquared = Math.max(dx * dx + dy * dy, 1);
      const distance = Math.sqrt(distanceSquared);
      const force = (REPULSION * alpha) / distanceSquared;
      push(a, b, (dx / distance) * force, (dy / distance) * force);
    }
  }
}

function pullLinksTogether(simulation: Simulation): void {
  for (const link of simulation.links) {
    const a = simulation.byId.get(link.from), b = simulation.byId.get(link.to);
    if (!a || !b) continue;
    const dx = b.home.x - a.home.x, dy = b.home.y - a.home.y;
    const distance = Math.sqrt(dx * dx + dy * dy) || 1;
    const stretch = distance - LINK_LENGTH - a.radius - b.radius;
    const force = stretch * PULL * Math.min(link.weight, 4) * simulation.alpha;
    push(a, b, (dx / distance) * force, (dy / distance) * force);
  }
}

function moveTowardsTheMiddle(simulation: Simulation): void {
  const middleX = simulation.width / 2, middleY = simulation.height / 2;
  for (const node of simulation.nodes) {
    if (node.isPinned) {
      node.vx = 0;
      node.vy = 0;
      continue;
    }
    node.vx += (middleX - node.home.x) * CENTER * simulation.alpha;
    node.vy += (middleY - node.home.y) * CENTER * simulation.alpha;
    node.vx *= DAMPING;
    node.vy *= DAMPING;
    node.home.x += node.vx;
    node.home.y += node.vy;
  }
}

function tick(simulation: Simulation): void {
  pushApart(simulation);
  pullLinksTogether(simulation);
  moveTowardsTheMiddle(simulation);
  simulation.alpha *= ALPHA_DECAY;
}
