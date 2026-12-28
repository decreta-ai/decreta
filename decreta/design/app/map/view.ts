// Where the map is looked at from: panned by (x, y) and zoomed by scale.
import type { Node } from "./layout";

export type View = { scale: number; x: number; y: number };

const MOST_ZOOMED_IN = 4;
const MOST_ZOOMED_OUT = 0.2;
const FIT_PADDING = 60;
const LABEL_ROOM = 30;

export function transformOf(view: View): string {
  return `translate(${view.x},${view.y}) scale(${view.scale})`;
}

export function fittedView(nodes: Node[], width: number, height: number): View {
  const left = Math.min(...nodes.map((node) => node.x - node.radius));
  const right = Math.max(...nodes.map((node) => node.x + node.radius));
  const top = Math.min(...nodes.map((node) => node.y - node.radius));
  const bottom = Math.max(...nodes.map((node) => node.y + node.radius + LABEL_ROOM));
  const fittedWidth = right - left + FIT_PADDING * 2;
  const fittedHeight = bottom - top + FIT_PADDING * 2;
  const scale = Math.min(width / fittedWidth, height / fittedHeight, 1.6);
  return {
    scale,
    x: width / 2 - ((left + right) / 2) * scale,
    y: height / 2 - ((top + bottom) / 2) * scale,
  };
}

export function isInView(node: Node, view: View, width: number, height: number): boolean {
  const x = node.x * view.scale + view.x, y = node.y * view.scale + view.y;
  const radius = node.radius * view.scale;
  return x >= radius && x <= width - radius && y >= radius && y <= height - radius;
}

export function viewCentredOn(node: Node, view: View, width: number, height: number): View {
  return { ...view, x: width / 2 - node.x * view.scale, y: height / 2 - node.y * view.scale };
}

// The point given, such as the one under the pointer, stays where it is as the map zooms around it.
export function zoomedView(view: View, x: number, y: number, factor: number): View {
  // Fitting a large map can go below the limit, and zooming out from there must not zoom in.
  const smallest = Math.min(MOST_ZOOMED_OUT, view.scale);
  const scale = Math.min(MOST_ZOOMED_IN, Math.max(smallest, view.scale * factor));
  return {
    scale,
    x: x - ((x - view.x) / view.scale) * scale,
    y: y - ((y - view.y) / view.scale) * scale,
  };
}

/** Part of the way from one view to another: quick at first, then easing into place. */
export function betweenViews(from: View, to: View, progress: number): View {
  const eased = 1 - (1 - progress) ** 3;
  const between = (start: number, end: number) => start + (end - start) * eased;
  return { scale: between(from.scale, to.scale), x: between(from.x, to.x), y: between(from.y, to.y) };
}
