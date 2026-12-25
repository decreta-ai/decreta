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

export function viewCentredOn(node: Node, view: View, width: number, height: number): View {
  return { ...view, x: width / 2 - node.x * view.scale, y: height / 2 - node.y * view.scale };
}

// The point under the pointer stays where it is as the map zooms around it.
export function zoomedView(view: View, pointerX: number, pointerY: number, isZoomingIn: boolean): View {
  const wanted = view.scale * (isZoomingIn ? 1.1 : 0.9);
  const scale = Math.min(MOST_ZOOMED_IN, Math.max(MOST_ZOOMED_OUT, wanted));
  return {
    scale,
    x: pointerX - ((pointerX - view.x) / view.scale) * scale,
    y: pointerY - ((pointerY - view.y) / view.scale) * scale,
  };
}
