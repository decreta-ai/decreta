// The line under a decision's title: where it stands, who made it and when.
import { displayName, shortDate } from "../people";
import type { Decision } from "../map-types";
import { StateTag, type StateOf } from "./state";

export function FactsLine({ decision, stateOf, date }: { decision: Decision; stateOf: StateOf; date: string }) {
  const facts = [displayName(decision.author), shortDate(date), decision.labels.includes("replaced") && "Replaced"];
  return (
    <span className="facts-line">
      <StateTag decision={decision} stateOf={stateOf} />
      {facts.filter(Boolean).join(" · ")}
    </span>
  );
}
