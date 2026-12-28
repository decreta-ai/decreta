// The order of every list of decisions, and the controls that change it.
import type { Decision } from "../map-types";
import { Option } from "./filter";

const SORT_NAMES = { updated: "Last modified", created: "Created" };
type SortBy = keyof typeof SORT_NAMES;

export type Sort = { by: SortBy; isNewestFirst: boolean };

export function sorted(decisions: Decision[], { by, isNewestFirst }: Sort): Decision[] {
  const direction = isNewestFirst ? -1 : 1;
  return [...decisions].sort((a, b) => direction * (Date.parse(a[by]) - Date.parse(b[by])));
}

export function SortBar({ sort, onSort }: { sort: Sort; onSort: (sort: Sort) => void }) {
  return (
    <Option name="Order">
      <div className="sort-bar">
        <select aria-label="Sort decisions by" value={sort.by} onChange={(event) => onSort({ ...sort, by: event.target.value as SortBy })}>
          {(Object.keys(SORT_NAMES) as SortBy[]).map((by) => <option key={by} value={by}>{SORT_NAMES[by]}</option>)}
        </select>
        <button className="quiet-button" type="button" onClick={() => onSort({ ...sort, isNewestFirst: !sort.isNewestFirst })}>
          {sort.isNewestFirst ? "Newest first ↓" : "Oldest first ↑"}
        </button>
      </div>
    </Option>
  );
}
