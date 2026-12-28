// Where a decision stands, and the colour that says so: on its topic's circle, on its tag in the
// list and in the key on the map. The colours are in app.css, one .is-… rule for each.
import type { Concept, Decision, TeamMap } from "../map-types";
import { isInFlight } from "../people";

// The first that fits a decision is its state, and a topic wears the first any of its decisions has.
const STATE_NAMES = {
  waiting: "To review",
  locked: "Locked",
  unpushed: "Not pushed yet",
  unmerged: "Not merged yet",
  merged: "Merged",
};
export type State = keyof typeof STATE_NAMES;
export const STATES = Object.keys(STATE_NAMES) as State[];

export type StateOf = (decision: Decision) => State;

export function statesOn(map: TeamMap): StateOf {
  const waitingIds = new Set(map.reviews_waiting_on_you.map((waiting) => waiting.id));
  return (decision) => {
    if (waitingIds.has(decision.id)) return "waiting";
    if (decision.is_decree) return "locked";
    if (!isInFlight(decision.stage)) return "merged";
    return decision.stage === "proposed" ? "unmerged" : "unpushed";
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
  return <span className={`chip state is-${state}`}>{STATE_NAMES[state]}</span>;
}

type MapKeyProps = { concepts: Concept[]; stateOf: StateOf; chosen: State[]; onChoose: (chosen: State[]) => void };

/** What the colours mean; pressing one keeps only the decisions in that state, or stops doing so. */
export function MapKey({ concepts, stateOf, chosen, onChoose }: MapKeyProps) {
  const shown = new Set(concepts.map((concept) => stateOfTopic(concept, stateOf)));
  return (
    <ul className="map-key" aria-label="What the colours mean">
      {STATES.filter((state) => shown.has(state) || chosen.includes(state)).map((state) => (
        <li key={state}>
          <button
            className={`is-${state}`}
            type="button"
            aria-pressed={chosen.includes(state)}
            title={chosen.includes(state) ? "Show the other states too" : `Show only: ${STATE_NAMES[state]}`}
            onClick={() => onChoose(chosen.includes(state) ? chosen.filter((each) => each !== state) : [...chosen, state])}
          >
            {STATE_NAMES[state]}
          </button>
        </li>
      ))}
    </ul>
  );
}
