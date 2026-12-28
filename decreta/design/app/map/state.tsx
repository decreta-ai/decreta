// Where a decision stands, and the colour that says so: on its topic's circle, on its tag in the
// list and in the key on the map. The colours are in app.css, one .is-… rule for each.
import type { Concept, Decision, TeamMap } from "../map-types";
import { isInFlight, stageName } from "../people";

// The first that fits a decision is its state, and a topic wears the first any of its decisions has.
const STATE_NAMES = {
  waiting: "To review",
  locked: "Locked",
  unmerged: "Not merged yet",
  merged: "Merged",
};
export type State = keyof typeof STATE_NAMES;
const STATES = Object.keys(STATE_NAMES) as State[];

export type StateOf = (decision: Decision) => State;

export function statesOn(map: TeamMap): StateOf {
  const waitingIds = new Set(map.reviews_waiting_on_you.map((waiting) => waiting.id));
  return (decision) => {
    if (waitingIds.has(decision.id)) return "waiting";
    if (decision.is_decree) return "locked";
    return isInFlight(decision.stage) ? "unmerged" : "merged";
  };
}

export function stateOfTopic(concept: Concept, stateOf: StateOf): State {
  const states = new Set(concept.decisions.map(stateOf));
  return STATES.find((state) => states.has(state)) ?? "merged";
}

export function stateName(state: State): string {
  return STATE_NAMES[state];
}

/** Such as "1 locked"; merged goes without saying. */
export function countsByState(concept: Concept, stateOf: StateOf): string[] {
  const states = concept.decisions.map(stateOf);
  return STATES.filter((state) => state !== "merged" && states.includes(state)).map((state) => (
    `${states.filter((each) => each === state).length} ${STATE_NAMES[state].toLowerCase()}`
  ));
}

export function StateTag({ decision, stateOf }: { decision: Decision; stateOf: StateOf }) {
  const state = stateOf(decision);
  const name = state === "unmerged" ? stageName(decision.stage) : STATE_NAMES[state];
  return <span className={`chip state is-${state}`}>{name}</span>;
}

export function MapKey({ concepts, stateOf }: { concepts: Concept[]; stateOf: StateOf }) {
  const shown = new Set(concepts.map((concept) => stateOfTopic(concept, stateOf)));
  return (
    <ul className="map-key" aria-label="What the colours mean">
      {STATES.filter((state) => shown.has(state)).map((state) => (
        <li key={state} className={`is-${state}`}>{STATE_NAMES[state]}</li>
      ))}
    </ul>
  );
}
