// Which decisions are kept in view, by where they stand and who made them, and the button that
// opens this and every other choice about the list.
import type { ReactNode } from "react";
import { MultiSelect } from "../Menu";
import { displayName } from "../people";
import type { Decision } from "../map-types";
import { STATES, stateName, type State, type StateOf } from "./state";

// An empty choice keeps everything.
export type Filter = { states: State[]; authors: string[] };
export const NO_FILTER: Filter = { states: [], authors: [] };

export function isFiltering(filter: Filter): boolean {
  return filter.states.length > 0 || filter.authors.length > 0;
}

export function passes(decision: Decision, filter: Filter, stateOf: StateOf): boolean {
  return (!filter.states.length || filter.states.includes(stateOf(decision))) && (!filter.authors.length || filter.authors.includes(decision.author.email));
}

type FilterChoicesProps = { all: Decision[]; stateOf: StateOf; filter: Filter; onFilter: (filter: Filter) => void };

export function FilterChoices({ all, stateOf, filter, onFilter }: FilterChoicesProps) {
  const states = new Set(all.map(stateOf));
  const names = new Map(all.map(({ author }) => [author.email, displayName(author)]));
  const nameOf = (email: string) => names.get(email) ?? email;
  // One chosen stays listed after their last decision leaves the map, so they can be unticked.
  const authors = [...new Set([...names.keys(), ...filter.authors])].sort((one, other) => nameOf(one).localeCompare(nameOf(other)));
  return (
    <>
      <Option name="State">
        <MultiSelect
          label="State"
          many="states"
          options={STATES.filter((state) => states.has(state) || filter.states.includes(state))}
          nameOf={stateName}
          chosen={filter.states}
          none="Any state"
          onChoose={(chosen) => onFilter({ ...filter, states: chosen })}
        />
      </Option>
      <Option name="Person">
        <MultiSelect
          label="Person"
          many="people"
          options={authors}
          nameOf={nameOf}
          chosen={filter.authors}
          none="Everyone"
          onChoose={(chosen) => onFilter({ ...filter, authors: chosen })}
        />
      </Option>
      {isFiltering(filter) && <button className="link-button" type="button" onClick={() => onFilter(NO_FILTER)}>Clear filters</button>}
    </>
  );
}

type OptionsButtonProps = { isOpen: boolean; filter: Filter; onToggle: () => void };

export function OptionsButton({ isOpen, filter, onToggle }: OptionsButtonProps) {
  const isOn = isFiltering(filter);
  const label = isOn ? "Filter and sort, some decisions are left out" : "Filter and sort";
  return (
    <button
      className={isOn ? "icon-button options-button is-filtering" : "icon-button options-button"}
      type="button"
      aria-label={label}
      aria-expanded={isOpen}
      title={label}
      onClick={onToggle}
    >
      <svg className="map-sign" viewBox="0 0 16 16" aria-hidden="true"><path d="M1 4h14M4 8h8M6.5 12h3" /></svg>
    </button>
  );
}

export function Option({ name, children }: { name: string; children: ReactNode }) {
  return <div><p className="label">{name}</p>{children}</div>;
}
