// The order of every list of decisions, and the controls that change it.
import type { Decision } from "../map-types";
import { Select } from "../Menu";
import { choose, type Preferences } from "../preferences";
import { Option } from "./filter";

const SORT_NAMES = { updated: "Last modified", created: "Created" };

export type Sort = Pick<Preferences, "sort_by" | "newest_first">;

export function sorted(decisions: Decision[], { sort_by: by, newest_first: isNewestFirst }: Sort): Decision[] {
  const direction = isNewestFirst ? -1 : 1;
  return [...decisions].sort((a, b) => direction * (Date.parse(a[by]) - Date.parse(b[by])));
}

export function SortBar({ sort }: { sort: Sort }) {
  return (
    <Option name="Order">
      <div className="sort-bar">
        <Select
          label="Sort decisions by"
          options={["updated", "created"]}
          nameOf={(by) => SORT_NAMES[by]}
          chosen={sort.sort_by}
          onChoose={(by) => choose({ sort_by: by })}
        />
        <button className="quiet-button" type="button" onClick={() => choose({ newest_first: !sort.newest_first })}>
          {sort.newest_first ? "Newest first ↓" : "Oldest first ↑"}
        </button>
      </div>
    </Option>
  );
}
