export type Evidence = {
  id: string;
  text: string;
  title: string;
  organization: string;
  source_url: string;
  page: number;
  jurisdiction: string;
  similarity: number;
  lexical_coverage: number;
  title_ko?: string;
  summary_ko?: string;
  summary_label?: string;
  jurisdiction_ko?: string;
};
export type Event = {
  seq: number;
  node: string;
  kind: string;
  message: string;
  at: string;
  action?: string;
  evidence_ids?: string[];
  target_address?: string;
};
export type Analysis = {
  transaction_count: number;
  successful_value_transfers: number;
  outgoing_count: number;
  incoming_count: number;
  counterparty_count: number;
  sent_eth: string;
  received_eth: string;
  failed_count: number;
  complete: boolean;
  counterparties: { address: string; count: number }[];
  repeated_counterparties: { address: string; count: number }[];
};
export type Tx = {
  hash: string;
  block: number;
  timestamp: string;
  from: string;
  to: string;
  value_wei: string;
  success: boolean;
  asset: string;
};
export type Expansion = {
  address: string;
  status: string;
  reason: string;
  error?: string;
  transactions: Tx[];
  evidence_ids: string[];
};
export type Review = {
  reviewer: string;
  decision: string;
  comment: string;
  at: string;
  evidence_status: string;
};
export type Report = {
  stage: string;
  version: number;
  summary: string;
  priority: string;
  facts: Analysis;
  limitations: string[];
  missing_information: string[];
  evidence: Evidence[];
  expansions: Expansion[];
  review_history: Review[];
  engine: string;
  sanctions_matches: {
    address: string;
    entry_id: string;
    match_type: string;
    source_url: string;
  }[];
};
export type CaseRequest = {
  title: string;
  address: string;
  reason: string;
  start_block: number;
  end_block: number;
  mode: string;
  initial_query: string;
};
export type Case = {
  id: string;
  status: string;
  created_at: string;
  request: CaseRequest;
  analysis?: Analysis;
  data?: {
    transactions: Tx[];
    collected_at?: string;
    scope: string;
    source_url: string;
  };
  evidence?: Evidence[];
  checklist?: {
    id: string;
    question: string;
    status: string;
    basis: string;
    evidence_ids: string[];
  }[];
  events: Event[];
  report?: Report;
  searches?: number;
  expansions?: Expansion[];
  engine?: string;
  error?: string;
  retrieval_history?: { query: string; evidence_ids: string[]; at: string }[];
};
export type DemoCase = CaseRequest & {
  key: string;
  description: string;
  transaction_count: number;
  collected_at: string;
  source_url: string;
};
export type CaseSummary = {
  id: string;
  title: string;
  address: string;
  status: string;
  created_at: string;
  priority?: string;
};
export type Health = {
  status: string;
  reasoning_mode: string;
  live_available: boolean;
  retrieval_mode: string;
  chunk_count: number;
  documents: {
    id: string;
    title?: string;
    organization?: string;
    pages?: number;
    status: string;
    source_url: string;
    error?: string;
  }[];
};
