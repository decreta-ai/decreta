import { plural } from "../people";
import type { Concept, Decision, Link } from "../map-types";

const UNFILED = ":unfiled";

const REASONS: Record<string, string> = {
  replaces: "replacement", mentions: "mention", related: "related link", files: "shared file",
};

export function isUnfiled(conceptId: string): boolean {
  return conceptId === UNFILED;
}

export function reasonsText(link: Link): string {
  return Object.entries(link.reasons)
    .map(([kind, count]) => plural(count, REASONS[kind] || kind))
    .join(", ");
}

export function linksTouching(conceptId: string, links: Link[]): Link[] {
  return links.filter((link) => link.from === conceptId || link.to === conceptId);
}

export function otherEnd(link: Link, conceptId: string): string {
  return link.from === conceptId ? link.to : link.from;
}

export function conceptHolding(concepts: Concept[], decisionId: string): Concept | undefined {
  return concepts.find((concept) => concept.decisions.some((decision) => decision.id === decisionId));
}

export function decisionWithId(concepts: Concept[], decisionId: string): Decision | undefined {
  return conceptHolding(concepts, decisionId)?.decisions.find((decision) => decision.id === decisionId);
}

export function decisionIdsIn(concepts: Concept[]): Set<string> {
  return new Set(concepts.flatMap((concept) => concept.decisions.map((decision) => decision.id)));
}
