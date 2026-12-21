// Investigation workspace types (mirror backend/app/schemas/investigation_workspace.py).
export interface WorkspaceInvestigation {
  id: string
  organization_id: string
  title: string
  description: string | null
  status: string
  priority: string
  assigned_user_id: string | null
  linked_event_ids: string[]
  evidence_refs: string[]
  review_status: string
  resolution_notes: string | null
  purpose: string | null
  scope: string | null
  collaborator_user_ids: string[]
  tags: string[]
  closure_reason: string | null
  closed_at: string | null
  archived_at: string | null
  is_restricted: boolean
  created_at: string
  updated_at: string
  due_date?: string | null
}

export interface InvestigationTask {
  id: string
  investigation_id: string
  title: string
  assignee_user_id: string | null
  due_date: string | null
  done_at: string | null
  done_by_user_id: string | null
  created_by_user_id: string | null
  created_at: string
  updated_at: string
}
export interface InvestigationTemplate {
  key: string
  name: string
  description: string
  priority: string
  tags: string[]
  purpose: string
  tasks: string[]
  /** built_in templates come with the application; organization ones are defined by an administrator. */
  source: 'built_in' | 'organization'
  id: string | null
}
export interface InvestigationTemplateInput { name: string; description: string; priority: string; tags: string[]; purpose: string; tasks: string[] }
export interface WorkTask { task_id: string; investigation_id: string; investigation_title: string; title: string; due_date: string | null; created_at: string }
export interface InvestigationMember { id: string; user_id: string; role: string; created_at: string }
export interface StatusHistoryEntry { id: string; from_status: string | null; to_status: string; reason: string | null; changed_by_user_id: string | null; created_at: string }

export interface RecordSummary {
  record_type: string
  record_id: string
  title: string | null
  summary: string | null
  source_id: string | null
  review_status: string | null
  data_quality: string
  primary_time: string | null
  primary_time_kind: string | null
  origin?: string
  tags?: string[]
  evidence_status?: string
  superseded?: boolean
}
export interface InvestigationLink {
  id: string
  record_type: string
  record_id: string
  note: string | null
  created_at: string
  linked_by_user_id: string | null
  summary: RecordSummary | null
  resolvable: boolean
}

export interface EvidenceDetail {
  id: string
  evidence_type: string
  title: string
  summary: string | null
  event_id: string | null
  observation_id: string | null
  raw_record_id: string | null
  media_asset_id: string | null
  detection_result_id: string | null
  source_id: string | null
  external_reference_uri: string | null
  content: string | null
  integrity_hash: string | null
  integrity_hash_algorithm: string | null
  hash_recorded_at: string | null
  access_classification: string
  review_status: string
  captured_at: string | null
  processing_version: string | null
  supersedes_evidence_id: string | null
  superseded_by_evidence_id: string | null
  /** Admiralty grading: source reliability A-F, information credibility 1-6 */
  source_reliability?: string | null
  info_credibility?: string | null
  graded_at?: string | null
  created_by_user_id: string | null
  created_at: string
}
export interface RegisterEvidenceResult { evidence: EvidenceDetail; reused_existing: boolean; link_id: string }
export interface RegisterEvidencePayload {
  evidence_type: string
  title: string
  summary?: string
  record_id?: string
  event_id?: string
  observation_id?: string
  content?: string
  external_reference_uri?: string
  claimed_hash?: string
  access_classification?: string
}

export interface ProvenanceNode {
  role: string
  record_type: string
  record_id: string | null
  label: string
  available: boolean
  [extra: string]: unknown
}
export interface Provenance {
  evidence_id: string
  evidence_type: string
  source_reference: string | null
  times: { registered_at: string | null; captured_at: string | null; hash_recorded_at: string | null }
  processing_version: string | null
  integrity_hash: string | null
  integrity_hash_algorithm: string | null
  access_classification: string
  review_status: string
  chain: ProvenanceNode[]
  limitations: string[]
}
export interface IntegrityCheck {
  id: string
  evidence_id: string
  result: 'match' | 'mismatch' | 'original_unavailable' | 'no_recorded_hash' | 'not_file_backed'
  algorithm: string | null
  recorded_hash: string | null
  computed_hash: string | null
  detail: string | null
  checked_by_user_id: string | null
  created_at: string
  disclaimer?: string | null
}

export interface TimelineEntry {
  entry_id: string
  record_type: string
  record_id: string
  time_kind: string
  timestamp: string | null
  time_known: boolean
  assumed_utc: boolean
  original_timezone: string | null
  missing_time_note: string | null
  title: string
  source_id: string | null
  details: Record<string, unknown>
}
export interface TimelinePage {
  items: TimelineEntry[]
  total: number
  page: number
  page_size: number
  truncated: boolean
  unknown_time_entries: number
  notice: string
  timestamp_semantics: string
}
export interface TimelineQuery {
  start?: string
  end?: string
  record_type?: string[]
  time_kind?: string[]
  page?: number
  page_size?: number
}

export interface InvestigationNote {
  id: string
  investigation_id: string
  evidence_id: string | null
  parent_note_id: string | null
  note_kind: 'observed_fact' | 'analyst_interpretation' | 'hypothesis' | 'review_question'
  body: string
  tags: string[]
  category: string | null
  author_user_id: string | null
  assignee_user_id: string | null
  resolution_status: string | null
  resolved_by_user_id: string | null
  resolved_at: string | null
  version: number
  /** Pinned notes come first and appear on the Overview (at most 5 per case). */
  pinned_at?: string | null
  pinned_by_user_id?: string | null
  created_at: string
  updated_at: string
}
export interface NoteRevision { version: number; note_kind: string; body: string; tags: string[]; changed_by_user_id: string | null; change_summary: string | null; created_at: string }
export interface NoteKindInfo { kind: string; description: string }
/** Someone who can open the investigation, and so is notified when @mentioned in a note. */
export interface MentionableUser { id: string; username: string; display_name: string }

export interface WorkInvestigation { id: string; title: string; status: string; priority: string; is_restricted: boolean; updated_at: string; due_date?: string | null }
export interface WorkQuestion { note_id: string; investigation_id: string; investigation_title: string; body: string; author_name: string | null; created_at: string }
/** GET /investigations/my-work: what is waiting for the signed-in person. */
export interface MyWork {
  assigned: WorkInvestigation[]
  assigned_total: number
  to_review: WorkInvestigation[]
  to_review_total: number
  questions: WorkQuestion[]
  questions_total: number
  following: WorkInvestigation[]
  following_total: number
  overdue_total?: number
  tasks?: WorkTask[]
  tasks_total?: number
}

export interface FollowState { following: boolean; follower_count: number }

export interface SearchPage { items: RecordSummary[]; total: number; page: number; page_size: number; note: string }
export interface SearchQuery { q?: string; record_type?: string[]; data_quality?: string; evidence_status?: string; tag?: string; start?: string; end?: string; page?: number }
export interface RelationshipView {
  relationship_id: string
  relationship_type: string
  source: { record_type: string; record_id: string }
  target: { record_type: string; record_id: string }
  origin: string
  origin_label: string
  review_status: string
  is_confirmed: boolean
  explanation: string
}
export interface RelationshipsResult { items: RelationshipView[]; total: number; notice: string }

export interface WorkspaceDashboardSummary {
  by_status: Record<string, number>
  open_by_priority: Record<string, number>
  total: number
  open_review_questions: number
  review_questions_assigned_to_me: number
  recent_activity: { id: string; title: string; status: string; priority: string; updated_at: string }[]
}
export interface InvestigationAuditEntry { id: string; action: string; actor_user_id: string | null; outcome: string; created_at: string; details: Record<string, unknown> }

/** POST /investigations/bulk-update. Leave a field out to keep it; null clears assignee or due date. */
export interface InvestigationBulkUpdate {
  investigation_ids: string[]
  priority?: string
  assigned_user_id?: string | null
  due_date?: string | null
  add_tags?: string[]
  remove_tags?: string[]
}
export interface InvestigationBulkResult {
  updated: string[]
  unchanged: string[]
  skipped: { id: string; reason: 'not_found' | 'archived' | 'too_many_tags' | string }[]
}

/** A person's own named filter set for a list page (GET/POST /saved-views). `query` is the address query. */
export interface SavedView { id: string; page: string; name: string; query: string; created_at: string; updated_at: string }

/** GET /investigations/{id}/relations: links phrased from the viewed case; hidden ones only counted. */
export interface InvestigationRelation {
  id: string
  kind: 'related' | 'duplicate' | 'follow_up'
  direction: 'outgoing' | 'incoming'
  label: string
  note: string
  created_at: string
  other: { id: string; title: string; status: string; priority: string }
}
export interface RelationList { items: InvestigationRelation[]; hidden_count: number }
export interface TaskProgress { open: number; done: number }
export interface CalendarItem {
  type: 'investigation' | 'task'
  id: string
  investigation_id: string
  title: string
  investigation_title: string
  due_date: string
  priority: string
  status: string
}
/** GET/PUT /organization/case-policy */
export interface CasePolicy {
  due_days: Record<'low' | 'normal' | 'high' | 'urgent', number | null>
  close_requires_tasks_done: boolean
  close_requires_challenges_answered: boolean
}

// ---- structured analysis ----
export type AchRating = 'CC' | 'C' | 'N' | 'I' | 'II' | 'NA'
export type AchWeight = 'low' | 'medium' | 'high'
export interface AchHypothesis {
  id: string
  title: string
  description: string
  status: 'open' | 'favoured' | 'rejected'
  score: { inconsistency: number; consistency: number; inconsistent_items: number; rated: number }
}
export interface AchItem {
  id: string
  label: string
  evidence_id: string | null
  evidence_title: string | null
  evidence_grade: string | null
  weight: AchWeight
  ratings: Record<string, AchRating>
  /** null when fewer than two hypotheses carry a meaningful rating */
  diagnostic: boolean | null
}
export interface AchMatrix {
  hypotheses: AchHypothesis[]
  items: AchItem[]
  ranking: string[]
  summary: { least_inconsistent: string | null; non_diagnostic_items: number; unrated_cells: number; cells: number }
}
export type AssumptionStatus = 'untested' | 'supported' | 'caveated' | 'unsupported'
export interface KeyAssumption {
  id: string
  statement: string
  status: AssumptionStatus
  basis: string
  wrong_if: string
  hypothesis_id: string | null
  created_by_user_id: string | null
  reviewed_by_user_id: string | null
  reviewed_at: string | null
  created_at: string
}
export interface AnalyticChallenge {
  id: string
  target_type: 'case' | 'hypothesis' | 'assumption'
  target_id: string | null
  body: string
  status: 'open' | 'answered' | 'withdrawn'
  raised_by_user_id: string | null
  response: string
  outcome: 'accepted' | 'rebutted' | null
  responded_by_user_id: string | null
  responded_at: string | null
  created_at: string
}
export interface EvidenceGrade {
  evidence_id: string
  source_reliability: string | null
  info_credibility: string | null
  grade: string | null
  reliability_label: string | null
  credibility_label: string | null
  graded_by_user_id: string | null
  graded_at: string | null
}
export interface WordingBand { label: string; min: number; max: number }
export interface WordingSpan { text: string; start: number; end: number }
export interface WordingResult {
  terms: (WordingSpan & { band: WordingBand })[]
  hedges: WordingSpan[]
  findings: { kind: 'vague' | 'stacked' | 'mixed' | 'confidence'; sentence: string; message: string }[]
  summary: { probability_terms: number; vague_hedges: number; implied_range: [number, number] | null; scale: WordingBand[] }
}

// ---- case continuity and oversight ----
export interface CaseDecision {
  id: string
  title: string
  decision: string
  rationale: string
  alternatives: string
  status: 'active' | 'superseded' | 'reversed'
  decided_by_user_id: string | null
  supersedes_id: string | null
  superseded_by_id: string | null
  reversed_reason: string
  reversed_by_user_id: string | null
  reversed_at: string | null
  created_at: string
}
export interface HandoverSnapshot {
  status?: string
  priority?: string
  due_date?: string | null
  health_score?: number | null
  health_factors?: string[]
  open_tasks?: number
  open_challenges?: number
  weak_assumptions?: number
  leading_hypothesis?: string | null
}
export interface CaseHandover {
  id: string
  investigation_id: string
  from_user_id: string | null
  to_user_id: string | null
  summary: string
  next_steps: string
  open_questions: string
  risks: string
  snapshot: HandoverSnapshot
  reassigned: boolean
  status: 'pending' | 'acknowledged' | 'cancelled'
  acknowledged_at: string | null
  ack_note: string
  created_at: string
}
export interface PendingHandover { id: string; investigation_id: string; investigation_title: string; from_name: string | null; summary: string; created_at: string }
export type HealthGrade = 'healthy' | 'watch' | 'at_risk'
export interface HealthFactor { key: string; impact: number; label: string; detail: string; tab: string }
export interface CaseHealth { score: number | null; grade: HealthGrade | null; factors: HealthFactor[]; last_activity_at: string | null; idle_days: number | null }
export interface StaleItem {
  id: string
  title: string
  status: string
  priority: string
  due_date: string | null
  assigned_user_id: string | null
  assignee_name: string | null
  last_activity_at: string | null
  idle_days: number
  health_score: number | null
  health_grade: HealthGrade | null
}
export interface StaleReport { days: number; total: number; in_progress: number; buckets: Record<'14_29' | '30_59' | '60_plus', number>; items: StaleItem[] }
export interface WorkloadRow {
  open_cases: number
  by_priority: Record<'urgent' | 'high' | 'normal' | 'low', number>
  overdue_cases: number
  due_this_week: number
  at_risk_cases: number
  stale_cases: number
  open_tasks: number
  overdue_tasks: number
  pending_handovers: number
}
export interface WorkloadPerson extends WorkloadRow { user_id: string; name: string; role: string }
export interface WorkloadReport { people: WorkloadPerson[]; unassigned: WorkloadRow; stale_days: number; totals: { open_cases: number; open_tasks: number } }

// ---- indicators & warnings, requirements, briefing, comparison ----
export type IndicatorStatus = 'not_observed' | 'possible' | 'observed' | 'confirmed'
export type WarningLevel = 'low' | 'elevated' | 'high' | 'critical'
export interface WarningProblemSummary {
  id: string
  title: string
  description: string
  indicator_count: number
  counts: Record<IndicatorStatus, number>
  percent: number
  level: WarningLevel
  trend: number
  last_change_at: string | null
  created_at: string
}
export interface WarningIndicator {
  id: string
  title: string
  description: string
  weight: 1 | 2 | 3
  status: IndicatorStatus
  investigation_id: string | null
  investigation_title: string | null
  investigation_hidden: boolean
  changed_at: string | null
  changed_by: string | null
}
export interface WarningEvent { id: string; indicator_id: string; indicator_title: string; from_status: IndicatorStatus; to_status: IndicatorStatus; note: string; user_name: string | null; created_at: string }
export interface WarningProblemDetail extends WarningProblemSummary { indicators: WarningIndicator[]; events: WarningEvent[] }
export type RequirementStatus = 'open' | 'partially_answered' | 'answered' | 'closed'
export interface IntelRequirement {
  id: string
  code: string
  question: string
  priority: 1 | 2 | 3
  status: RequirementStatus
  ltiov: string | null
  owner_user_id: string | null
  owner_name: string | null
  answer: string
  overdue: boolean
  created_at: string
  updated_at: string
  cases: { id: string; title: string; status: string; priority: string }[]
  hidden_cases: number
  collection: { total: number; active: number; reported: number }
}
export interface CaseRequirement { id: string; code: string; question: string; priority: number; status: RequirementStatus; ltiov: string | null; overdue: boolean }
export interface CaseBriefing { investigation_id: string; title: string; generated_at: string; sections: { key: string; heading: string; lines: string[] }[]; markdown: string }
export interface RedactResult { pieces: { text: string; category: string | null }[]; counts: { category: string; label: string; count: number }[]; redacted_text: string }
export interface ComparedCase {
  id: string
  title: string
  status: string
  priority: string
  due_date: string | null
  created_at: string
  assigned_user_id: string | null
  assignee_name: string | null
  tags: string[]
  health_score: number | null
  health_grade: HealthGrade | null
  idle_days: number | null
  evidence: { id: string; title: string; grade: string | null }[]
  record_count: number
  hypotheses: number
  leading_hypothesis: string | null
  requirements: { id: string; code: string }[]
  people: { id: string; name: string }[]
}
export interface CaseComparison {
  cases: ComparedCase[]
  shared: {
    tags: string[]
    evidence: { id: string; title: string }[]
    records: { record_type: string; record_id: string }[]
    people: { id: string; name: string }[]
    requirements: { id: string; code: string }[]
  }
}

// ---- key judgments & calibration, chronology, collection plan ----
export type JudgmentConfidence = 'low' | 'moderate' | 'high'
export interface KeyJudgment {
  id: string
  investigation_id: string
  statement: string
  probability: number
  term: string
  confidence: JudgmentConfidence
  resolve_by: string | null
  status: 'open' | 'resolved' | 'withdrawn'
  outcome: boolean | null
  outcome_note: string
  resolved_at: string | null
  resolved_by_name: string | null
  author_user_id: string | null
  author_name: string | null
  revisions: { probability: number; confidence: string; at: string; by: string | null; reason: string }[]
  overdue: boolean
  brier: number | null
  created_at: string
}
export interface AwaitingJudgment extends KeyJudgment { investigation_title: string }
export interface CalibrationBin { from: number; to: number; n: number; mean_probability: number | null; observed: number | null }
export interface CalibrationScore {
  n: number
  brier: number | null
  skill: number | null
  base_rate: number | null
  overconfidence: number | null
  reliable: boolean
  bins: CalibrationBin[]
}
export interface CalibrationPerson extends Omit<CalibrationScore, 'bins'> { user_id: string | null; name: string }
export interface CalibrationReport {
  organization: CalibrationScore
  mine: CalibrationScore
  people: CalibrationPerson[]
  by_confidence: { confidence: JudgmentConfidence; n: number; brier: number | null }[]
  open: number
  min_reliable: number
}
export type ChronologyCertainty = 'confirmed' | 'reported' | 'inferred'
export interface ChronologyEntry {
  id: string
  title: string
  detail: string
  starts_at: string
  ends_at: string | null
  certainty: ChronologyCertainty
  actors: string[]
  location: string
  evidence_id: string | null
  evidence_title: string | null
  evidence_hidden: boolean
  created_at: string
}
export interface ChronologyConflict { a_id: string; b_id: string; actors: string[]; locations: string[]; kind: 'contradiction' | 'tension'; message: string }
export interface Chronology {
  entries: ChronologyEntry[]
  conflicts: ChronologyConflict[]
  gaps: { after_id: string; before_id: string; from: string; to: string; hours: number }[]
  unsupported: string[]
  span: { from: string; to: string } | null
}
export type CollectionSource = 'human' | 'signals' | 'imagery' | 'open_source' | 'sensor' | 'records' | 'partner' | 'other'
export type CollectionStatus = 'planned' | 'tasked' | 'collecting' | 'reported' | 'cancelled'
export interface CollectionTask {
  id: string
  requirement_id: string
  requirement_code: string
  title: string
  source_type: CollectionSource
  status: CollectionStatus
  assigned_user_id: string | null
  assignee_name: string | null
  due_date: string | null
  overdue: boolean
  result: string
  investigation_id: string | null
  investigation_title: string | null
  investigation_hidden: boolean
  created_at: string
  updated_at: string
}
export interface CollectionMatrixRow {
  id: string
  code: string
  question: string
  priority: number
  ltiov: string | null
  cells: Record<CollectionSource, { active: number; reported: number }>
  active: number
  reported: number
  overdue: number
  uncovered: boolean
}
export interface CollectionMatrix {
  sources: CollectionSource[]
  used_sources: CollectionSource[]
  rows: CollectionMatrixRow[]
  uncovered: number
  overdue: number
  mine: CollectionTask[]
}

// ---- source registry, tradecraft review, actor index ----
export type IntelSourceKind = 'human' | 'technical' | 'open_source' | 'partner' | 'document'
export type IntelSourceStatus = 'active' | 'under_review' | 'suspended' | 'retired'
export interface SourceTrackRecord {
  graded: number
  judged: number
  corroborated: number
  refuted: number
  corroboration_rate: number | null
  credibility: Record<'1' | '2' | '3' | '4' | '5' | '6', number>
  trend: { month: string; graded: number; corroborated: number; rate: number }[]
  flag: 'below_stated' | 'above_stated' | null
  min_graded: number
}
export interface IntelSource {
  id: string
  codename: string
  kind: IntelSourceKind
  description: string
  status: IntelSourceStatus
  stated_reliability: string | null
  handler_user_id: string | null
  handler_name: string | null
  evidence_count: number
  hidden_evidence: number
  record: SourceTrackRecord
  created_at: string
  updated_at: string
}
export interface IntelSourceDetail extends IntelSource {
  evidence: { id: string; title: string; evidence_type: string; grade: string | null; graded_at: string | null; created_at: string }[]
}
export interface SourceRef { id: string; codename: string; kind: string; status: string; stated_reliability: string | null }
export type TradecraftRating = 'meets' | 'partially' | 'not_met' | 'na'
export interface TradecraftReview {
  id: string
  reviewer_name: string
  reviewer_user_id: string | null
  ratings: Record<string, { rating: TradecraftRating; comment: string }>
  summary: string
  score: number | null
  self_review: boolean
  created_at: string
}
export interface TradecraftOverview {
  standards: { key: string; title: string; description: string }[]
  signals: Record<string, { ok: boolean | null; text: string }>
  reviews: TradecraftReview[]
  latest_score: number | null
}
export interface ActorSummary {
  key: string
  name: string
  entries: number
  cases: { id: string; title: string }[]
  first_seen: string
  last_seen: string
  places: string[]
  with: string[]
}
export interface ActorIndex { actors: ActorSummary[]; total: number; multi_case: number }
export interface ActorTimeline {
  name: string
  entries: { id: string; investigation_id: string; investigation_title: string; title: string; starts_at: string; ends_at: string | null; certainty: ChronologyCertainty; location: string; actors: string[] }[]
  conflicts: (ChronologyConflict & { cross_case: boolean })[]
}
export type DeceptionAnswerValue = 'yes' | 'partly' | 'no' | 'unknown'
export interface DeceptionCheck {
  id: string
  answers: Record<string, { answer: DeceptionAnswerValue; note: string }>
  summary: string
  risk: number
  level: 'low' | 'moderate' | 'high'
  groups: Record<string, number>
  assessed_by_name: string
  created_at: string
}
export interface DeceptionOverview {
  groups: { key: string; title: string; questions: { key: string; text: string }[] }[]
  hints: Record<string, string>
  checks: DeceptionCheck[]
}
export type ProductStatus = 'draft' | 'coordination' | 'published' | 'withdrawn'
export type ProductMarking = 'unclassified' | 'internal' | 'restricted'
export type CoordinationPosition = 'concur' | 'concur_with_comment' | 'non_concur'
export interface IntelProduct {
  id: string
  investigation_id: string
  investigation_title: string
  title: string
  bluf: string
  body: string
  marking: ProductMarking
  status: ProductStatus
  version: number
  author_user_id: string | null
  author_name: string | null
  published_at: string | null
  published_by_name: string | null
  judgments: { id: string; statement: string; probability: number; term: string; confidence: string; status: string; outcome: boolean | null }[]
  coordination: { user_id: string; name: string; position: CoordinationPosition | null; comment: string; answered_at: string | null }[]
  alternative_views: { name: string; comment: string }[]
  ready_to_publish: boolean
  earlier_answers: number
  awaiting_me: boolean
  created_at: string
  updated_at: string
}
export type CauseCategory = 'evidence' | 'source' | 'assumption' | 'deception' | 'bias' | 'events' | 'other'
export type CauseStatus = 'open' | 'mitigated' | 'dismissed'
export interface PremortemCause {
  id: string
  text: string
  category: CauseCategory
  likelihood: number
  impact: number
  risk: number
  mitigation: string
  signpost: string
  status: CauseStatus
  indicator_id: string | null
  indicator: { id: string; problem_id: string; status: string } | null
  author_name: string | null
  created_at: string
  updated_at: string
}
export interface Premortem {
  causes: PremortemCause[]
  summary: { grid: number[][]; open: number; mitigated: number; dismissed: number; high: number; unmitigated_high: number; watched: number; categories: { category: string; count: number }[] }
  categories: CauseCategory[]
}
export type Quadrant = 'high_high' | 'low_high' | 'low_low' | 'high_low'
export interface ScenarioAxis { name: string; low: string; high: string }
export interface ScenarioFuture { title: string; narrative: string; signposts: string[] }
export interface ScenarioMatrix {
  id: string
  investigation_id: string
  focal_question: string
  x: ScenarioAxis
  y: ScenarioAxis
  quadrants: Record<Quadrant, ScenarioFuture>
  trajectory: { x: number; y: number; note: string; at: string; by_name: string; quadrant: Quadrant }[]
  current: Quadrant | null
  drift: { distance: number; from_quadrant: Quadrant; to_quadrant: Quadrant; crossed: boolean } | null
  author_name: string | null
  created_at: string
  updated_at: string
}
export interface BayesEntry {
  id: string
  label: string
  evidence_id: string | null
  evidence_title: string | null
  p_if_true: number
  p_if_false: number
  note: string
  author_name: string | null
  created_at: string
  lr: number
  diagnosticity: number
  before: number
  after: number
  direction: 'supports' | 'undermines' | 'neutral'
  non_diagnostic: boolean
}
export interface BayesLedger {
  judgment_id: string
  statement: string
  status: string
  prior: number
  stated: number
  stated_term: string
  implied: number
  implied_term: string
  gap: number
  gap_flag: boolean
  entries: BayesEntry[]
  most_diagnostic: string | null
  non_diagnostic: number
}
export type ReportingRelation = 'repeats' | 'cites' | 'same_origin'
export interface ReportingLinkRow { id: string; evidence_id: string; source_evidence_id: string; relation: ReportingRelation; note: string }
export interface EvidenceReportingLinks {
  sources: (ReportingLinkRow & { other: { id: string; title: string } })[]
  repeated_by: (ReportingLinkRow & { other: { id: string; title: string } })[]
}
export interface ChainNode { id: string; title: string; in_case: boolean; credibility: string | null }
export interface ReportingChains {
  apparent: number
  independent: number
  shared_clusters: number
  clusters: { origin: ChainNode[]; circular: boolean; items: ChainNode[]; shared: boolean }[]
  cycles: ChainNode[][]
  false_confirmations: ChainNode[]
  links: ReportingLinkRow[]
  nodes: ChainNode[]
}
export type ArgumentKind = 'claim' | 'reason' | 'objection' | 'rebuttal' | 'evidence'
export interface ArgumentNode {
  id: string
  parent_id: string | null
  kind: ArgumentKind
  text: string
  strength: number
  evidence_id: string | null
  evidence_title: string | null
  evidence_grade: string | null
  standing: boolean
  author_name: string | null
  created_at: string
}
export interface ArgumentMapData {
  nodes: ArgumentNode[]
  claims: { id: string; verdict: 'supported' | 'contested' | 'challenged' | 'unsupported'; standing_reasons: number; standing_objections: number; unanswered_objections: string[]; ungrounded_reasons: string[] }[]
}
export interface PatternOfLife {
  grid: number[][]
  by_day: number[]
  by_hour: number[]
  total: number
  peak: { day: string; hour: number; count: number; busiest_day: string; busiest_hour: number } | null
  quiet: { from_hour: number; to_hour: number; hours: number } | null
  off_pattern: { id: string; title: string; investigation_id: string; investigation_title: string; day: string; hour: number; at: string }[]
  days: string[]
  scope: 'case' | 'actor'
  actor: string | null
  actors: string[]
  cases?: number | null
}
