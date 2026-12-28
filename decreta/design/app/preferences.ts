// What a reader chose about how the page looks. This browser keeps it, so the page opens that
// way at once; Decreta Cloud also saves it with their account, for their other browsers.
import { useSyncExternalStore } from "react";

export type Preferences = {
  theme: "light" | "dark";
  hides_map: boolean;
  lists_all: boolean;
  sort_by: "updated" | "created";
  newest_first: boolean;
};

const KEY = "decreta-preferences";
const DEFAULTS: Preferences = { theme: "light", hides_map: false, lists_all: false, sort_by: "updated", newest_first: true };

const listeners = new Set<() => void>();
let current = { ...DEFAULTS, ...savedHere() };
let saveElsewhere: (chosen: Partial<Preferences>) => void = () => {};

function savedHere(): Partial<Preferences> {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "{}");
  } catch {
    return {};
  }
}

export function applyPreferences(chosen: Partial<Preferences> = {}): void {
  current = { ...current, ...chosen };
  document.documentElement.dataset.theme = current.theme;
  try {
    localStorage.setItem(KEY, JSON.stringify(current));
  } catch {
    // Private browsing can refuse storage; the choice still holds for this visit.
  }
  listeners.forEach((listener) => listener());
}

export function choose(chosen: Partial<Preferences>): void {
  applyPreferences(chosen);
  saveElsewhere(chosen);
}

export function alsoSavePreferencesWith(save: (chosen: Partial<Preferences>) => void): void {
  saveElsewhere = save;
}

export function usePreferences(): Preferences {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => current,
  );
}
