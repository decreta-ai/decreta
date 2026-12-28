// What the search box keeps in view: typing filters by words; an answered question also
// keeps the decisions Claude said answer it.
import type { Answers, Concept, Decision, Flight, Person } from "../map-types";

export type Search = { query: string; answers: Answers | null };

function hasQuery(text: string | null, query: string): boolean {
  return !!text && text.toLowerCase().includes(query);
}

function matchesPerson(person: Person, query: string): boolean {
  return hasQuery(person.name, query) || hasQuery(person.github, query) || hasQuery(person.email, query);
}

function isAnswer(decisionId: string, { query, answers }: Search): boolean {
  return !!answers?.ids && answers.question.toLowerCase() === query && answers.ids.includes(decisionId);
}

export function matchesDecision(decision: Decision, search: Search): boolean {
  const { query } = search;
  return !query || hasQuery(decision.title, query) || matchesPerson(decision.author, query) ||
    hasQuery(decision.branch, query) || isAnswer(decision.id, search);
}

export function matchesConcept(concept: Concept, search: Search): boolean {
  return !search.query || hasQuery(concept.name, search.query) ||
    concept.decisions.some((decision) => matchesDecision(decision, search));
}

export function matchesBranch(flight: Flight, search: Search): boolean {
  const { query } = search;
  return !query || hasQuery(flight.branch, query) || matchesPerson(flight.author, query) ||
    flight.decisions.some((decision) => hasQuery(decision.title, query) || isAnswer(decision.id, search));
}
