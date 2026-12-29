// The force layout, as in decreta graph: concepts push each other apart, links pull their
// ends together, and a weak pull to the middle keeps the map from drifting off.
import type { Concept, Link } from "../map-types";

const REPULSION = 26000;
const PULL = 0.015;
const LINK_LENGTH = 220;
const CENTER = 0.008;
// Between two circles, so the name under the upper one fits.
const LEAST_GAP = 36;
const DAMPING = 0.8;
const PASSES = 8;
const ALPHA_DECAY = 0.985;
export const SETTLED_ALPHA = 0.01;

export type Node = {
  id: string;
  x: number;
  y: number;
  vx: number;
  vy: number;
  radius: number;
  isPinned: boolean;
};

export type Simulation = {
  nodes: Node[];
  byId: Map<string, Node>;
  links: Link[];
  // The one being dragged, which the others make way for.
  held: Node | null;
  alpha: number;
  width: number;
  height: number;
};

export function radiusOf(concept: Concept): number {
  return 16 + 7 * Math.sqrt(concept.decisions.length);
}

export function emptySimulation(): Simulation {
  return { nodes: [], byId: new Map(), links: [], held: null, alpha: 1, width: 800, height: 600 };
}

// Concepts the map already showed keep their place, so a refresh does not reshuffle it.
export function placeConcepts(simulation: Simulation, concepts: Concept[], links: Link[]): void {
  const isFirstDraw = simulation.nodes.length === 0;
  const nodes = concepts.map((concept, index) => {
    const known = simulation.byId.get(concept.id);
    const angle = (2 * Math.PI * index) / concepts.length;
    return {
      id: concept.id,
      x: known ? known.x : simulation.width / 2 + Math.cos(angle) * 250,
      y: known ? known.y : simulation.height / 2 + Math.sin(angle) * 200,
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
      const dx = a.x - b.x, dy = a.y - b.y;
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
    const dx = b.x - a.x, dy = b.y - a.y;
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
    node.vx += (middleX - node.x) * CENTER * simulation.alpha;
    node.vy += (middleY - node.y) * CENTER * simulation.alpha;
    node.vx *= DAMPING;
    node.vy *= DAMPING;
    node.x += node.vx;
    node.y += node.vy;
  }
}

// However strongly a circle is pulled or dragged, it never ends up on top of another. Even one
// dropped in place earlier makes way.
function keepApart({ nodes, held }: Simulation): void {
  for (let i = 0; i < nodes.length; i++) {
    for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j];
      const dx = a.x - b.x, dy = a.y - b.y;
      const distance = Math.hypot(dx, dy);
      const overlap = a.radius + b.radius + LEAST_GAP - distance;
      if (overlap <= 0) continue;
      // Two in the very same place part sideways.
      const awayX = distance ? dx / distance : 1, awayY = distance ? dy / distance : 0;
      const shareOfA = a === held ? 0 : b === held ? 1 : 0.5;
      a.x += awayX * overlap * shareOfA;
      a.y += awayY * overlap * shareOfA;
      b.x -= awayX * overlap * (1 - shareOfA);
      b.y -= awayY * overlap * (1 - shareOfA);
    }
  }
}

export function tick(simulation: Simulation): void {
  pushApart(simulation);
  pullLinksTogether(simulation);
  moveTowardsTheMiddle(simulation);
  // Again and again, as making way for one can push into the next.
  for (let pass = 0; pass < PASSES; pass++) keepApart(simulation);
  simulation.alpha *= ALPHA_DECAY;
}
