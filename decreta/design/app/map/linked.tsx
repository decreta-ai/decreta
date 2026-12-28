// The decisions linked to one: those it names, those that name it and those about the same files.
import type { Decision, DecisionLink } from "../map-types";
import { FactsLine } from "./FactsLine";
import type { StateOf } from "./state";

// Said of the linked decision, by whether this one names it or it names this one.
const NAMED_HERE: Record<DecisionLink["kind"], string> = {
  replaces: "Replaced by this", mentions: "Mentioned here", related: "Related",
};
const NAMES_THIS: Record<DecisionLink["kind"], string> = {
  replaces: "Replaces this", mentions: "Mentions this", related: "Related",
};

function reasonsBetween(decision: Decision, other: Decision): string[] {
  const reasons = [
    ...decision.links.filter((link) => link.id === other.id).map((link) => NAMED_HERE[link.kind]),
    ...other.links.filter((link) => link.id === decision.id).map((link) => NAMES_THIS[link.kind]),
    ...decision.paths.filter((path) => other.paths.includes(path)).map((path) => `Same file: ${path}`),
  ];
  return [...new Set(reasons)];
}

type Linked = { other: Decision; reasons: string[] };

export function linkedTo(decision: Decision, all: Decision[]): Linked[] {
  return all.filter((other) => other.id !== decision.id)
    .map((other) => ({ other, reasons: reasonsBetween(decision, other) }))
    .filter(({ reasons }) => reasons.length > 0);
}

type LinkedDecisionsProps = { links: Linked[]; stateOf: StateOf; onOpen: (decisionId: string) => void };

export function LinkedDecisions({ links, stateOf, onOpen }: LinkedDecisionsProps) {
  return (
    <ul className="decisions">
      {links.map(({ other, reasons }) => (
        <li key={other.id}>
          <button type="button" onClick={() => onOpen(other.id)}>
            <span className="decision-title">{other.title}</span>
            <span className="link-reasons">{reasons.join(" · ")}</span>
            <FactsLine decision={other} stateOf={stateOf} date={other.updated} />
          </button>
        </li>
      ))}
    </ul>
  );
}
