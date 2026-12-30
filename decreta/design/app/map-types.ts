// The map's data: the same shape whether Decreta Cloud serves it or decreta graph writes it.
// Someone who has left the organisation is still named.
export type Person = {
  email: string;
  name: string | null;
  github: string | null;
  avatar: string | null;
};
export type Comment = { author: Person; text: string; at: string };

export type HistoryAction = "recorded" | "brought_in" | "reworded" | "locked" | "unlocked" | "visibility_changed";

// Who changed a decision, what they did and when, newest first.
export type HistoryEvent = { action: HistoryAction; by: Person; at: string };

export type ReviewStatus = "waiting" | "approved" | "changes_requested";

export type Review = {
  id: number;
  requested_by: Person;
  reviewer: Person;
  status: ReviewStatus;
  note: string | null;
  at: string;
  answered_at: string | null;
};

// A pull request or Linear issue a decision is about. One with no id came with the decision's sources.
export type WorkLink = { id: number | null; kind: "pull_request" | "issue"; url: string; name: string };

// What a decision says about another; the page works out the other way round, and shared files.
export type DecisionLink = { id: string; kind: "replaces" | "mentions" | "related" };

export type Decision = {
  id: string;
  title: string;
  labels: string[];
  date: string;
  created: string;
  updated: string;
  body: string;
  tags: string[];
  paths: string[];
  sources: string[];
  stage: string;
  branch: string | null;
  is_decree: boolean;
  author: Person;
  contributors: Person[];
  agent_sessions: string[];
  comments: Comment[];
  reviews: Review[];
  work: WorkLink[];
  links: DecisionLink[];
  contradicts: { id: string; title: string }[];
};

export type Concept = { id: string; name: string; summary: string; decisions: Decision[] };

export type Link = { from: string; to: string; weight: number; reasons: Record<string, number> };

export type MemberOnMap = Person & { id: number };

export type ReviewWaiting = { review: number; id: string; title: string };

export type TeamMap = {
  concepts: Concept[];
  links: Link[];
  people: MemberOnMap[];
  reviews_waiting_on_you: ReviewWaiting[];
};

export type Answers = { question: string; ids: string[] | null; error: string };
