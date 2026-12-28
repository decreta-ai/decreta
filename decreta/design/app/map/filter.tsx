// Which decisions are kept in view, by where they stand and who made them, and the button that
// opens this and every other choice about the list.
import type { ReactNode } from "react";
import { MultiSelect } from "../Menu";
import { displayName } from "../people";
import type { Decision } from "../map-types";
import { STATES, stateName, type State, type StateOf } from "./state";

// An empty choice keeps everything.
export type Filter = { state: State | ""; authors: string[] };
export const NO_FILTER: Filter = { state: "", authors: [] };

export function passes(decision: Decision, filter: Filter, stateOf: StateOf): boolean {
  return (!filter.state || stateOf(decision) === filter.state) && (!filter.authors.length || filter.authors.includes(decision.author.email));
}

type FilterChoicesProps = { all: Decision[]; stateOf: StateOf; filter: Filter; onFilter: (filter: Filter) => void };

export function FilterChoices({ all, stateOf, filter, onFilter }: FilterChoicesProps) {
  const states = new Set(all.map(stateOf));
  const names = new Map(all.map(({ author }) => [author.email, displayName(author)]));
  const nameOf = (email: string) => names.get(email) ?? email;
  const authors = [...names.keys()].sort((one, other) => nameOf(one).localeCompare(nameOf(other)));
  return (
    <>
      <Option name="State">
        <select aria-label="State" value={filter.state} onChange={(event) => onFilter({ ...filter, state: event.target.value as State | "" })}>
          <option value="">Any state</option>
          {STATES.filter((state) => states.has(state) || state === filter.state).map((state) => (
            <option key={state} value={state}>{stateName(state)}</option>
          ))}
        </select>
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
    </>
  );
}

type OptionsButtonProps = { isOpen: boolean; filter: Filter; onToggle: () => void };

export function OptionsButton({ isOpen, filter, onToggle }: OptionsButtonProps) {
  const isFiltering = !!filter.state || filter.authors.length > 0;
  const label = isFiltering ? "Filter and sort, some decisions are left out" : "Filter and sort";
  return (
    <button
      className={isFiltering ? "icon-button options-button is-filtering" : "icon-button options-button"}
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
