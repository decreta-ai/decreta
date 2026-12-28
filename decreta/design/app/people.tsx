import type { Person } from "./map-types";

// A name when GitHub gave one, then the GitHub login, then the email.
export function displayName(person: Person): string {
  return person.name || person.github || person.email;
}

export function plural(count: number, word: string): string {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

function initialsOf(person: Person): string {
  const words = displayName(person).replace(/[^A-Za-z0-9]/g, " ").trim().split(/\s+/);
  return words.slice(0, 2).map((word) => word.charAt(0)).join("").toUpperCase();
}

// Only a secure picture is shown, so a profile cannot point the page at a plain http address.
export function Avatar({ person, isSmall = false }: { person: Person; isSmall?: boolean }) {
  const className = isSmall ? "avatar small" : "avatar";
  if (person.avatar?.startsWith("https://")) {
    return <img className={className} src={person.avatar} alt="" />;
  }
  return <span className={className}>{initialsOf(person) || "?"}</span>;
}

export function PersonRow({ person }: { person: Person }) {
  return (
    <div className="person">
      <Avatar person={person} />
      <div className="person-text">
        <div className="person-name">{displayName(person)}</div>
        <div className="person-handle">{person.github ? `@${person.github}` : person.email}</div>
      </div>
    </div>
  );
}

const STAGE_NAMES: Record<string, string> = {
  local: "Not pushed yet",
  in_progress: "Not pushed yet",
  proposed: "Not merged yet",
};

export function isInFlight(stage: string): boolean {
  return stage in STAGE_NAMES;
}

export function stageName(stage: string): string | undefined {
  return STAGE_NAMES[stage];
}

// The year is only said when it is not this one.
export function shortDate(isoDate: string): string {
  const date = new Date(isoDate);
  const year = date.getFullYear() === new Date().getFullYear() ? undefined : "numeric";
  return date.toLocaleDateString(undefined, { day: "numeric", month: "short", year });
}

export function shownDate(isoDate: string | null): string {
  return isoDate ? new Date(isoDate).toLocaleDateString() : "never";
}
