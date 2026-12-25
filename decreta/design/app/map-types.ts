// The map's data: the same shape whether Decreta Cloud serves it or decreta graph writes it.
// Only a label, so people see who decided what: a role changes no permission anywhere.
export type Role = "engineer" | "product";

// Someone who has left the organisation is still named, with no role.
export type Person = {
  email: string;
  name: string | null;
  github: string | null;
  avatar: string | null;
  role: Role | null;
};
export type Comment = { author: Person; text: string; at: string };

export type HistoryAction = "recorded" | "reworded" | "locked" | "unlocked" | "visibility_changed";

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
  contradicts: { id: string; title: string }[];
};

export type Concept = { id: string; name: string; summary: string; decisions: Decision[] };

export type Link = { from: string; to: string; weight: number; reasons: Record<string, number> };

export type Flight = {
  author: Person;
  branch: string;
  stage: string;
  decisions: { id: string; title: string; concept: string }[];
};

export type PersonWithCounts = Person & { id: number; decisions: number; in_flight: number };

export type ReviewWaiting = { review: number; id: string; title: string };

export type TeamMap = {
  concepts: Concept[];
  links: Link[];
  in_flight: Flight[];
  people: PersonWithCounts[];
  reviews_waiting_on_you: ReviewWaiting[];
};

export type Answers = { question: string; ids: string[] | null; error: string };
