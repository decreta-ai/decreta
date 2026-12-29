// How the map's circles make way: each has a place of its own, steps aside when another is
// dragged over it, and goes back once it can. No two are ever on top of each other.
export type Place = { x: number; y: number };

export type Circle = Place & {
  home: Place;
  radius: number;
  // Of two circles that meet, the one dragged last stays and the other makes way.
  dragOrder: number;
};

// Between two circles, so the name under the upper one fits.
const LEAST_GAP = 36;
// How much of the way home a circle goes in each frame.
const RETURN = 0.15;
// The pull home weakens each frame after the last drag, so the circles always come to rest,
// even where going home and making way never quite balance.
const COOLING = 0.98;
const COLD = 0.01;
const PASSES = 24;
// How far round a circle in its way one goes in each pass, when its home is on the other side.
const TURN = 0.05;
const STILL = 0.05;

export function startDrag(circles: Circle[], dragged: Circle): void {
  dragged.dragOrder = 1 + Math.max(...circles.map((circle) => circle.dragOrder));
}

export function dragTo(dragged: Circle, place: Place): void {
  dragged.home = place;
  Object.assign(dragged, place);
}

// Where it was let go is its place from now on.
export function endDrag(dragged: Circle): void {
  dragged.home = { x: dragged.x, y: dragged.y };
}

// Moves every circle by one frame. `warmth` is 1 after a drag, and what comes back is for the
// next frame: 0 once they are at rest.
export function moveCircles(circles: Circle[], warmth: number, keepInside: (circle: Circle) => void = () => {}): number {
  const before = circles.map(({ x, y }) => ({ x, y }));
  for (const circle of circles) {
    circle.x += (circle.home.x - circle.x) * RETURN * warmth;
    circle.y += (circle.home.y - circle.y) * RETURN * warmth;
    keepInside(circle);
  }
  // Again and again, as making way for one can push into the next.
  for (let pass = 0; pass < PASSES; pass++) {
    // One pushed against an edge can go no further, so then the dragged one gives way too.
    if (!partAll(circles, pass < PASSES / 2)) break;
    circles.forEach(keepInside);
  }
  const hasMoved = circles.some(({ x, y }, index) => Math.hypot(x - before[index].x, y - before[index].y) > STILL);
  return hasMoved && warmth > COLD ? warmth * COOLING : 0;
}

function partAll(circles: Circle[], isDraggedFirm: boolean): boolean {
  let hasParted = false;
  circles.forEach((a, index) => {
    for (const b of circles.slice(index + 1)) {
      const reach = a.radius + b.radius + LEAST_GAP;
      if (Math.hypot(b.x - a.x, b.y - a.y) >= reach - 0.01) continue;
      hasParted = true;
      const [firm, other] = a.dragOrder > b.dragOrder ? [a, b] : [b, a];
      const areEqual = !isDraggedFirm || a.dragOrder === b.dragOrder;
      part(firm, other, reach, areEqual ? 0.5 : 1);
    }
  });
  return hasParted;
}

function part(firm: Circle, other: Circle, reach: number, shareOfOther: number): void {
  const away = directionAway(firm, other);
  const moveX = firm.x + away.x * reach - other.x, moveY = firm.y + away.y * reach - other.y;
  other.x += moveX * shareOfOther;
  other.y += moveY * shareOfOther;
  firm.x -= moveX * (1 - shareOfOther);
  firm.y -= moveY * (1 - shareOfOther);
}

function directionAway(firm: Circle, other: Circle): Place {
  const dx = other.x - firm.x, dy = other.y - firm.y;
  const distance = Math.hypot(dx, dy);
  if (!distance) return { x: 1, y: 0 };
  const homeX = other.home.x - firm.x, homeY = other.home.y - firm.y;
  if (dx * homeX + dy * homeY >= 0) return { x: dx / distance, y: dy / distance };
  // Its home is behind the firm one, so it goes round, by the shorter side.
  const side = dx * homeY - dy * homeX < 0 ? -1 : 1;
  const angle = Math.atan2(dy, dx) + side * TURN;
  return { x: Math.cos(angle), y: Math.sin(angle) };
}
