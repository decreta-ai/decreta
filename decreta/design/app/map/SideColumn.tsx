// The side column: answers by meaning, reviews waiting on the reader, the latest decisions,
// branches in flight, then people. Shared by Decreta Cloud and decreta graph; Cloud adds its
// own button to the footer.
import { useState, type ReactNode } from "react";
import { Avatar, displayName, isInFlight, PersonRow, plural, RoleChip, StageChip } from "../people";
import type { Answers, Concept, Decision, Flight, PersonWithCounts, TeamMap } from "../map-types";
import { decisionWithId } from "./concepts";
import { isByRoleShown, matchesBranch, matchesDecision, type RoleShown, type Search } from "./matching";

type OpenDecision = (decisionId: string) => void;

type SideColumnProps = {
  map: TeamMap;
  search: Search;
  shownAnswers: Answers | null;
  roleShown: RoleShown;
  onChooseRole: (role: RoleShown) => void;
  onOpen: OpenDecision;
  isOpen: (decisionId: string) => boolean;
  selected: Concept | undefined;
  footer?: ReactNode;
  top?: ReactNode;
};

export function SideColumn(props: SideColumnProps) {
  const { map, search, shownAnswers, roleShown, onChooseRole, onOpen, isOpen, selected, footer, top } = props;
  return (
    <aside className="side">
      {top}
      {shownAnswers && <AnswersByMeaning answers={shownAnswers} concepts={map.concepts} onOpen={onOpen} />}
      <ReviewsWaiting map={map} onOpen={onOpen} />
      <RecentDecisions map={map} search={search} roleShown={roleShown} onOpen={onOpen} isOpen={isOpen} />
      <BranchesInFlight map={map} search={search} selected={selected} onOpen={onOpen} />
      <h2>Decided by</h2>
      <RoleFilter roleShown={roleShown} onChoose={onChooseRole} />
      <h2>People</h2>
      <ul className="people">
        {map.people.map((person) => (
          <PersonWithWork key={person.email} person={person} isShown={isByRoleShown(person, roleShown)} />
        ))}
      </ul>
      <SideFooter map={map}>{footer}</SideFooter>
    </aside>
  );
}

// How much the project holds, then whatever the page adds, such as connecting a machine.
export function SideFooter({ map, children }: { map?: TeamMap; children?: ReactNode }) {
  const decisions = map ? map.concepts.flatMap((concept) => concept.decisions) : [];
  const decrees = decisions.filter((decision) => decision.is_decree).length;
  return (
    <div className="side-footer">
      {map && <p className="tally">{`${plural(decisions.length, "decision")} · ${plural(decrees, "decree")}`}</p>}
      {children}
    </div>
  );
}

const MOST_RECENT_SHOWN = 6;

type SortBy = "updated" | "created";
const SORT_NAMES: Record<SortBy, string> = { updated: "Last updated", created: "Created" };

type RecentProps = {
  map: TeamMap;
  search: Search;
  roleShown: RoleShown;
  onOpen: OpenDecision;
  isOpen: (decisionId: string) => boolean;
};

// Every decision, sorted by when it was last updated or made, newest first unless the
// reader flips it; the first few show until the reader asks for all. Decrees carry the Clay dot.
function RecentDecisions({ map, search, roleShown, onOpen, isOpen }: RecentProps) {
  const [sortBy, setSortBy] = useState<SortBy>("updated");
  const [isNewestFirst, setIsNewestFirst] = useState(true);
  const [isShowingAll, setIsShowingAll] = useState(false);
  const sorted = map.concepts
    .flatMap((concept) => concept.decisions)
    .filter((decision) => matchesDecision(decision, search))
    .sort((a, b) => {
      const difference = Date.parse(a[sortBy]) - Date.parse(b[sortBy]);
      return isNewestFirst ? -difference : difference;
    });
  if (!sorted.length) return null;
  const shown = isShowingAll || search.query ? sorted : sorted.slice(0, MOST_RECENT_SHOWN);
  return (
    <>
      <div className="section-heading">
        <h2>Decisions</h2>
        {sorted.length > MOST_RECENT_SHOWN && !search.query && (
          <button className="link-button" type="button" aria-expanded={isShowingAll} onClick={() => setIsShowingAll(!isShowingAll)}>
            {isShowingAll ? "Show fewer" : `Show all ${sorted.length}`}
          </button>
        )}
      </div>
      <div className="sort-bar">
        <select aria-label="Sort decisions by" value={sortBy} onChange={(event) => setSortBy(event.target.value as SortBy)}>
          {(Object.keys(SORT_NAMES) as SortBy[]).map((key) => (
            <option key={key} value={key}>{SORT_NAMES[key]}</option>
          ))}
        </select>
        <button className="quiet-button" type="button" aria-label="Reverse the order" onClick={() => setIsNewestFirst(!isNewestFirst)}>
          {isNewestFirst ? "Newest first ↓" : "Oldest first ↑"}
        </button>
      </div>
      <ul className="recent">
        {shown.map((decision) => (
          <li key={decision.id} className={isByRoleShown(decision.author, roleShown) ? undefined : "other-role"}>
            <button type="button" aria-current={isOpen(decision.id) || undefined} onClick={() => onOpen(decision.id)}>
              <span className="recent-meta">
                <span>{decision[sortBy].slice(0, 10)}</span>
                <StandingLabel decision={decision} />
              </span>
              <span className="recent-title">{decision.title}</span>
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

function StandingLabel({ decision }: { decision: Decision }) {
  if (decision.is_decree) return <span className="standing decree">decree</span>;
  if (decision.labels.includes("replaced")) return <span className="standing">replaced</span>;
  if (isInFlight(decision.stage)) return <span className="standing">in flight</span>;
  return null;
}

const ROLE_CHOICES: { role: RoleShown; name: string }[] = [
  { role: "all", name: "All" },
  { role: "engineer", name: "Engineering" },
  { role: "product", name: "Product" },
];

function RoleFilter({ roleShown, onChoose }: { roleShown: RoleShown; onChoose: (role: RoleShown) => void }) {
  return (
    <div className="role-filter" role="group" aria-label="Show decisions by">
      {ROLE_CHOICES.map(({ role, name }) => (
        <button key={role} type="button" aria-pressed={role === roleShown} onClick={() => onChoose(role)}>
          {name}
        </button>
      ))}
    </div>
  );
}

function ReviewsWaiting({ map, onOpen }: { map: TeamMap; onOpen: OpenDecision }) {
  if (!map.reviews_waiting_on_you.length) return null;
  return (
    <>
      <h2>Waiting on your review</h2>
      <ul className="answers">
        {map.reviews_waiting_on_you.map((waiting) => (
          <li key={waiting.review}>
            <button type="button" onClick={() => onOpen(waiting.id)}>{waiting.title}</button>
          </li>
        ))}
      </ul>
    </>
  );
}

type AnswersProps = { answers: Answers; concepts: Concept[]; onOpen: OpenDecision };

function AnswersByMeaning(props: AnswersProps) {
  return (
    <>
      <h2>Answers by meaning</h2>
      <AnswerList {...props} />
    </>
  );
}

function AnswerList({ answers, concepts, onOpen }: AnswersProps) {
  if (answers.error) return <p className="hint">{answers.error}</p>;
  if (!answers.ids) return <p className="hint">Asking&hellip;</p>;
  const found = answers.ids.map((id) => decisionWithId(concepts, id)).filter((decision) => !!decision);
  if (!found.length) return <p className="hint">No decision answers that.</p>;
  return (
    <ul className="answers">
      {found.map((decision) => (
        <li key={decision.id}>
          <button type="button" onClick={() => onOpen(decision.id)}>{decision.title}</button>
        </li>
      ))}
    </ul>
  );
}

type BranchesProps = { map: TeamMap; search: Search; selected: Concept | undefined; onOpen: OpenDecision };

// There can be many branches, so the list stays folded until a topic is chosen, a search is
// typed, or the reader asks for it.
function BranchesInFlight({ map, search, selected, onOpen }: BranchesProps) {
  const [isShowingAll, setIsShowingAll] = useState(false);
  const flights = map.in_flight.filter((flight) => matchesBranch(flight, search));
  if (selected) {
    return (
      <>
        <h2>Branches in flight in {selected.name}</h2>
        <FlightsInTopic flights={flights} topic={selected} onOpen={onOpen} />
      </>
    );
  }
  const isShown = isShowingAll || !!search.query;
  return (
    <>
      <div className="section-heading">
        <h2>Branches in flight</h2>
        {!!map.in_flight.length && !search.query && (
          <button className="link-button" type="button" aria-expanded={isShown} onClick={() => setIsShowingAll(!isShown)}>
            {isShown ? "Hide" : `Show ${map.in_flight.length}`}
          </button>
        )}
      </div>
      {!flights.length && <p className="hint">{search.query ? "No branch matches." : NOTHING_IN_FLIGHT}</p>}
      {isShown && !!flights.length && <FlightsByTopic flights={flights} concepts={map.concepts} onOpen={onOpen} />}
      {!isShown && !!flights.length && <p className="hint">Choose a topic on the map to see its branches.</p>}
    </>
  );
}

const NOTHING_IN_FLIGHT =
  "Nothing in flight: every decision here is merged. Decisions made on a branch show up " +
  "here as soon as they are recorded, before the branch is even pushed.";

type FlightsProps = { flights: Flight[]; onOpen: OpenDecision };

function FlightsByTopic({ flights, concepts, onOpen }: FlightsProps & { concepts: Concept[] }) {
  const topics = concepts.filter((concept) => flights.some((flight) => isInTopic(flight, concept)));
  return (
    <>
      {topics.map((topic) => (
        <div key={topic.id}>
          <h3 className="flight-topic">{topic.name}</h3>
          <FlightsInTopic flights={flights} topic={topic} onOpen={onOpen} />
        </div>
      ))}
    </>
  );
}

function FlightsInTopic({ flights, topic, onOpen }: FlightsProps & { topic: Concept }) {
  const inTopic = flights.filter((flight) => isInTopic(flight, topic));
  if (!inTopic.length) return <p className="hint">Nothing in flight here: every decision in it is merged.</p>;
  return (
    <>
      {inTopic.map((flight) => (
        <FlightCard key={`${flight.author.email} ${flight.branch}`} flight={flight} topic={topic} onOpen={onOpen} />
      ))}
    </>
  );
}

function isInTopic(flight: Flight, topic: Concept): boolean {
  return flight.decisions.some((decision) => decision.concept === topic.id);
}

function FlightCard({ flight, topic, onOpen }: { flight: Flight; topic: Concept; onOpen: OpenDecision }) {
  return (
    <div className="branch">
      <div className="branch-top">
        <Avatar person={flight.author} isSmall />
        <span className="branch-name">{flight.branch}</span>
      </div>
      <div className="decision-meta">
        <span>{displayName(flight.author)}</span>
        <StageChip stage={flight.stage} />
      </div>
      <ul>
        {flight.decisions.filter((decision) => decision.concept === topic.id).map((decision) => (
          <li key={decision.id}>
            <button type="button" onClick={() => onOpen(decision.id)}>{decision.title}</button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function PersonWithWork({ person, isShown }: { person: PersonWithCounts; isShown: boolean }) {
  const inFlight = person.in_flight ? `, ${person.in_flight} in flight` : "";
  return (
    <li className={isShown ? undefined : "other-role"}>
      <PersonRow person={person} />
      <span className="person-work">
        <RoleChip role={person.role} />
        <span className="counts">{plural(person.decisions, "decision") + inFlight}</span>
      </span>
    </li>
  );
}
