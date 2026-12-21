// Thin typed fetch wrapper around the real /api/v1 backend. Every
// call here hits a real route in backend/app/api/routes/*.py -- there
// is no fabricated or mocked response anywhere in this file (Rule 3).
import type {
  EvidenceDetail,
  IntegrityCheck,
  InvestigationAuditEntry,
  InvestigationBulkResult,
  InvestigationBulkUpdate,
  InvestigationLink,
  InvestigationMember,
  InvestigationNote,
  FollowState,
  InvestigationTask,
  InvestigationTemplate,
  InvestigationTemplateInput,
  SavedView,
  InvestigationRelation,
  RelationList,
  TaskProgress,
  CalendarItem,
  CasePolicy,
  WarningProblemSummary,
  WarningProblemDetail,
  IntelRequirement,
  AwaitingJudgment,
  CalibrationReport,
  Chronology,
  CollectionMatrix,
  CollectionTask,
  KeyJudgment,
  ActorIndex,
  ActorTimeline,
  IntelSource,
  IntelSourceDetail,
  SourceRef,
  TradecraftOverview,
  CaseRequirement,
  CaseBriefing,
  RedactResult,
  CaseComparison,
  CaseDecision,
  CaseHandover,
  PendingHandover,
  CaseHealth,
  StaleReport,
  WorkloadReport,
  AchMatrix,
  AchRating,
  AchWeight,
  KeyAssumption,
  AnalyticChallenge,
  EvidenceGrade,
  WordingResult,
  MentionableUser,
  MyWork,
  NoteKindInfo,
  NoteRevision,
  Provenance,
  RegisterEvidencePayload,
  RegisterEvidenceResult,
  RelationshipsResult,
  SearchPage,
  SearchQuery,
  StatusHistoryEntry,
  TimelinePage,
  TimelineQuery,
  WorkspaceDashboardSummary,
  WorkspaceInvestigation,
  DeceptionOverview,
  IntelProduct,
  Premortem,
  ScenarioMatrix,
  ScenarioAxis,
  ScenarioFuture,
  BayesLedger,
  EvidenceReportingLinks,
  ReportingChains,
  ArgumentMapData,
  PatternOfLife,
} from '../types/workspace'
import type {
  AegisEvent,
  AssessmentReviewRecord,
  AssessmentScoreSnapshot,
  ClassificationEvaluation,
  ClassificationEvaluationRequest,
  EvaluationOverviewRow,
  Explanation,
  ModelOutput,
  ModelOutputPage,
  ModelOutputType,
  ReviewSummary,
  ScoringRules,
  ReviewDecision,
  AnomalyRunResult,
  Assessment,
  AssessmentEvidenceLink,
  AssessmentRevision,
  Asset,
  AuditRecord,
  ConfigValidationResult,
  ConnectivityCheckResult,
  Conflict,
  CrossSourceComparison,
  AuthSession,
  CurrentUser,
  CVModel,
  EvaluationDataset,
  DashboardSummary,
  QuickFindHit,
  AppNotification,
  NotificationPreferences,
  Watchlist,
  WatchlistInput,
  WatchlistPreview,
  DataQualitySummary,
  DataSource,
  DescriptiveStatistics,
  DetectConflictsResult,
  DetectionResult,
  Device,
  DeviceAdministrativeStatus,
  DeviceCapability,
  DeviceConfigBaseline,
  DeviceConfigState,
  DeviceConnectivityState,
  DeviceHealthReport,
  DeviceRegistrationResult,
  Evidence,
  FleetCapabilitySummaryEntry,
  FleetOverview,
  FleetSite,
  FleetSiteSummary,
  InfraAlertSeverity,
  InfraAlertStatus,
  InfrastructureAlert,
  LifecyclePreview,
  EvidenceRelationship,
  EventCorrelation,
  FusionJob,
  GeoRecordType,
  GeospatialOverview,
  GeospatialQueryResult,
  GraphResponse,
  InferenceJob,
  IngestionJob,
  Investigation,
  JobsSummary,
  LocationQualityRecord,
  LocationQualitySummary,
  MediaAsset,
  ModelEvaluationRun,
  Observation,
  ObservationAnomaly,
  Page,
  RawRecord,
  ReadinessResponse,
  RecomputeCorrelationsResult,
  ReviewHistoryEntry,
  RiskAssessment,
  Sensor,
  SensorHealth,
  SensorRawRecord,
  SpatialGridResult,
  SpatialRelationshipCandidate,
  SpatialRelationshipRunResult,
  SyncConflict,
  SyncConflictResolutionStrategy,
  SyncRecord,
  SyncRecordStatus,
  SyncQueueSummary,
  TemporalGapsResult,
  TimeBucketCountsResult,
  TimeSeriesResponse,
  Track,
  TrackAnnotation,
  TrackerConfigDefaults,
  TrackingEvaluationRun,
  TrackingJob,
  TrackingJobSummary,
  TrackMotion,
  TrackObservation,
  User,
  MfaChallenge,
  MfaStatus,
  Passkey,
  PasskeyOptions,
  TokenPair,
} from '../types/api'

const API_BASE = '/api/v1'
export const SESSION_EXPIRED_EVENT = 'aegis:session-expired'
/** Fired when the server says this session may only set up two-factor sign-in (organization
 *  policy changed while signed in): the auth context reloads the user and shows the setup gate. */
export const MFA_ENROLMENT_EVENT = 'aegis:mfa-enrolment-required'

// Browser session model ("cookie mode"): the short-lived access token is kept in
// memory only, and the refresh token lives in an HttpOnly, SameSite=Strict cookie the
// backend sets on /api/v1/auth -- page scripts never see it, so nothing long-lived is
// stored in localStorage. A reload restores the session through /auth/refresh.
export const SESSION_MODE_HEADERS = { 'X-Session-Mode': 'cookie' }

let accessToken: string | null = null

// Tokens stored by earlier versions of this app; removed on load, never read.
try {
  localStorage.removeItem('aegis_access_token')
  localStorage.removeItem('aegis_refresh_token')
} catch {
  // storage unavailable (private mode / blocked) -- nothing to clean up
}

export function setAccessToken(access: string) {
  accessToken = access
}

export function clearTokens() {
  accessToken = null
}

export function getAccessToken() {
  return accessToken
}

export class ApiError extends Error {
  status: number
  requestId: string | null
  constructor(status: number, message: string, requestId: string | null) {
    super(message)
    this.status = status
    this.requestId = requestId
  }
}

export async function request<T>(
  path: string,
  options: RequestInit = {},
  { retry = true }: { retry?: boolean } = {},
): Promise<T> {
  const headers = new Headers(options.headers)
  if (accessToken) {
    headers.set('Authorization', `Bearer ${accessToken}`)
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const response = await fetch(`${API_BASE}${path}`, { ...options, headers })

  if (response.status === 401 && retry && !path.startsWith('/auth/')) {
    const refreshed = await tryRefresh()
    if (refreshed) {
      return request<T>(path, options, { retry: false })
    }
  }

  if (!response.ok) {
    if (response.status === 403 && response.headers.get('X-Aegis-Mfa-Enrolment') === 'required') {
      window.dispatchEvent(new Event(MFA_ENROLMENT_EVENT))
    }
    let detail = `Request failed with status ${response.status}`
    let requestId: string | null = null
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') detail = body.detail
      else if (Array.isArray(body.detail)) {
        detail = body.detail.map((d: { loc?: string[]; msg?: string }) => `${d.loc?.join('.')}: ${d.msg}`).join('; ')
      }
      requestId = body.request_id ?? null
    } catch {
      // response had no JSON body -- keep the generic message
    }
    throw new ApiError(response.status, detail, requestId)
  }

  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

/** Authenticated text download (exports). Returns the body and the server-chosen filename. */
export async function requestText(path: string, retry = true): Promise<{ text: string; filename: string }> {
  const headers = new Headers()
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  const response = await fetch(`${API_BASE}${path}`, { headers })
  if (response.status === 401 && retry && (await tryRefresh())) return requestText(path, false)
  if (!response.ok) {
    let detail = `Request failed with status ${response.status}`
    let requestId: string | null = null
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') detail = body.detail
      requestId = body.request_id ?? null
    } catch {
      // keep generic message
    }
    throw new ApiError(response.status, detail, requestId)
  }
  const m = /filename="([^"]+)"/.exec(response.headers.get('content-disposition') ?? '')
  return { text: await response.text(), filename: m ? m[1] : 'scenario-export.txt' }
}

/** Like requestText, for CSV exports: also reports the server's X-Truncated header. */
async function requestCsv(path: string, retry = true): Promise<{ text: string; filename: string; truncated: boolean }> {
  const headers = new Headers()
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  const response = await fetch(`${API_BASE}${path}`, { headers })
  if (response.status === 401 && retry && (await tryRefresh())) return requestCsv(path, false)
  if (!response.ok) {
    let detail = `Export failed with status ${response.status}`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') detail = body.detail
    } catch {
      // keep generic message
    }
    throw new ApiError(response.status, detail, null)
  }
  const m = /filename="([^"]+)"/.exec(response.headers.get('content-disposition') ?? '')
  return { text: await response.text(), filename: m ? m[1] : 'export.csv', truncated: response.headers.get('x-truncated') === 'true' }
}

let refreshInFlight: Promise<boolean> | null = null

/** Get a new access token using the HttpOnly refresh cookie. Concurrent callers share
 *  one request. On failure the session is over: memory is cleared and the auth context
 *  is told, so the app returns to the login page instead of failing page by page. */
export function tryRefresh(): Promise<boolean> {
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      try {
        const response = await fetch(`${API_BASE}/auth/refresh`, { method: 'POST', headers: SESSION_MODE_HEADERS, credentials: 'same-origin' })
        if (!response.ok) {
          // Release the unread body; otherwise the request stays open in the browser.
          await response.body?.cancel().catch(() => undefined)
          // Only "the session is invalid" ends it. A rate limit or a server error is
          // transient and must not sign the user out.
          if (response.status === 401 || response.status === 403) {
            const hadSession = accessToken !== null
            clearTokens()
            if (hadSession) window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT))
          }
          return false
        }
        const body = await response.json()
        setAccessToken(body.access_token)
        return true
      } catch {
        return false
      } finally {
        refreshInFlight = null
      }
    })()
  }
  return refreshInFlight
}

export interface DemoInfo {
  enabled: boolean
  reset_hours?: number | null
}

export const api = {
  auth: {
    login: (username_or_email: string, password: string) =>
      request<TokenPair | MfaChallenge>('/auth/login', {
        method: 'POST',
        headers: SESSION_MODE_HEADERS,
        body: JSON.stringify({ username_or_email, password }),
      }),
    /** Second sign-in step: an authenticator code or a recovery code. */
    loginMfa: (mfa_token: string, code: string) =>
      request<TokenPair>('/auth/login/mfa', {
        method: 'POST',
        headers: SESSION_MODE_HEADERS,
        body: JSON.stringify({ mfa_token, code }),
      }),
    /** Second sign-in step with a passkey: a challenge, then the browser's signed answer. */
    loginPasskeyOptions: (mfa_token: string) =>
      request<PasskeyOptions>('/auth/login/passkey/options', { method: 'POST', body: JSON.stringify({ mfa_token }) }),
    loginPasskey: (mfa_token: string, challenge_id: string, credential: Record<string, unknown>) =>
      request<TokenPair>('/auth/login/passkey', {
        method: 'POST',
        headers: SESSION_MODE_HEADERS,
        body: JSON.stringify({ mfa_token, challenge_id, credential }),
      }),
    passkeys: {
      list: () => request<Passkey[]>('/auth/passkeys'),
      options: (current_password: string) =>
        request<PasskeyOptions>('/auth/passkeys/options', { method: 'POST', body: JSON.stringify({ current_password }) }),
      add: (challenge_id: string, credential: Record<string, unknown>, name: string) =>
        request<Passkey>('/auth/passkeys', { method: 'POST', body: JSON.stringify({ challenge_id, credential, name }) }),
      rename: (id: string, name: string) =>
        request<Passkey>(`/auth/passkeys/${id}`, { method: 'PATCH', body: JSON.stringify({ name }) }),
      remove: (id: string, current_password: string) =>
        request<void>(`/auth/passkeys/${id}/remove`, { method: 'POST', body: JSON.stringify({ current_password }) }),
    },
    mfaStatus: () => request<MfaStatus>('/auth/mfa'),
    mfaSetup: (current_password: string) =>
      request<{ secret: string; otpauth_uri: string }>('/auth/mfa/setup', { method: 'POST', body: JSON.stringify({ current_password }) }),
    mfaEnable: (code: string) =>
      request<{ recovery_codes: string[] }>('/auth/mfa/enable', { method: 'POST', body: JSON.stringify({ code }) }),
    mfaDisable: (current_password: string, code: string) =>
      request<void>('/auth/mfa/disable', { method: 'POST', body: JSON.stringify({ current_password, code }) }),
    mfaRecoveryCodes: (current_password: string, code: string) =>
      request<{ recovery_codes: string[] }>('/auth/mfa/recovery-codes', { method: 'POST', body: JSON.stringify({ current_password, code }) }),
    /** Ends this session on the server (its refresh and access tokens stop working) and clears the cookie.
     *  The session-mode header tells the server to read the HttpOnly cookie. */
    logout: () =>
      fetch(`${API_BASE}/auth/logout`, { method: 'POST', headers: SESSION_MODE_HEADERS, credentials: 'same-origin' }).then(
        (r) => void r.body?.cancel().catch(() => undefined),
      ),
    me: () => request<CurrentUser>('/auth/me'),
    /** The caller's own active sign-in sessions (one per browser or device). */
    sessions: () => request<AuthSession[]>('/auth/sessions'),
    revokeSession: (id: string) => request<void>(`/auth/sessions/${encodeURIComponent(id)}`, { method: 'DELETE' }),
    /** Signs out every session, this one included. */
    revokeAllSessions: () => request<void>('/auth/revoke-sessions', { method: 'POST' }),
    /** Ends every other session and returns a fresh token pair for this browser. */
    changePassword: (current_password: string, new_password: string) =>
      request<{ access_token: string; refresh_token: string | null; token_type: string }>('/auth/change-password', {
        method: 'POST',
        headers: SESSION_MODE_HEADERS,
        body: JSON.stringify({ current_password, new_password }),
      }),
    /** Public: whether this deployment is a public demo. It never returns an account or a password. */
    demo: () => request<DemoInfo>('/demo'),
    /** Public demo only: starts a guest session (the analyst account) with no password. */
    demoSession: () =>
      request<{ access_token: string; refresh_token: string | null; token_type: string }>('/demo/session', {
        method: 'POST',
        headers: SESSION_MODE_HEADERS,
      }),
  },
  health: {
    ready: () => request<ReadinessResponse>('/health/ready'),
    live: () => request<{ status: string }>('/health/live'),
  },
  dashboard: {
    summary: () => request<DashboardSummary>('/dashboard/summary'),
  },
  watchlists: {
    list: () => request<Watchlist[]>('/watchlists'),
    get: (id: string) => request<Watchlist>(`/watchlists/${id}`),
    create: (body: WatchlistInput) => request<Watchlist>('/watchlists', { method: 'POST', body: JSON.stringify(body) }),
    update: (id: string, body: WatchlistInput) => request<Watchlist>(`/watchlists/${id}`, { method: 'PUT', body: JSON.stringify(body) }),
    remove: (id: string) => request<void>(`/watchlists/${id}`, { method: 'DELETE' }),
    preview: (id: string) => request<WatchlistPreview>(`/watchlists/${id}/preview`),
  },
  notifications: {
    list: (unread = false, limit = 30, category?: 'watchlist' | 'investigation' | 'security') =>
      request<AppNotification[]>(`/notifications?unread=${unread}&limit=${limit}${category ? `&category=${category}` : ''}`),
    unreadCount: () => request<{ unread: number }>('/notifications/unread-count'),
    markRead: (id: string) => request<void>(`/notifications/${id}/read`, { method: 'POST' }),
    markAllRead: () => request<{ unread: number }>('/notifications/read-all', { method: 'POST' }),
    preferences: () => request<NotificationPreferences>('/notifications/preferences'),
    updatePreferences: (muted: string[]) =>
      request<NotificationPreferences>('/notifications/preferences', { method: 'PUT', body: JSON.stringify({ muted }) }),
  },
  search: {
    quick: (q: string) => request<QuickFindHit[]>(`/search/quick?q=${encodeURIComponent(q)}`),
  },
  sources: {
    list: (page = 1, pageSize = 50) => request<Page<DataSource>>(`/sources?page=${page}&page_size=${pageSize}`),
    create: (payload: {
      name: string
      source_type: string
      description?: string
      owner_team?: string
      connection_mode?: string
      config_metadata?: Record<string, unknown>
    }) => request<DataSource>('/sources', { method: 'POST', body: JSON.stringify(payload) }),
    update: (id: string, payload: Partial<{ status: string; description: string; owner_team: string; connection_mode: string; config_metadata: Record<string, unknown> }>) =>
      request<DataSource>(`/sources/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
    enable: (id: string) => request<DataSource>(`/sources/${id}/enable`, { method: 'POST' }),
    disable: (id: string) => request<DataSource>(`/sources/${id}/disable`, { method: 'POST' }),
    setReliability: (id: string, weight: number, reason: string) =>
      request<DataSource>(`/sources/${id}/reliability`, { method: 'PUT', body: JSON.stringify({ weight, reason }) }),
    validateConfig: (id: string) => request<ConfigValidationResult>(`/sources/${id}/validate-config`, { method: 'POST' }),
    checkConnectivity: (id: string) => request<ConnectivityCheckResult>(`/sources/${id}/check-connectivity`, { method: 'POST' }),
    run: (id: string) => request<IngestionJob>(`/sources/${id}/run`, { method: 'POST' }),
  },
  assets: {
    list: (page = 1, pageSize = 50) => request<Page<Asset>>(`/assets?page=${page}&page_size=${pageSize}`),
    create: (payload: Record<string, unknown>) =>
      request<Asset>('/assets', { method: 'POST', body: JSON.stringify(payload) }),
  },
  sensors: {
    list: (
      params: { page?: number; page_size?: number; category?: string; lifecycle_status?: string; sensor_type?: string; measurement_type?: string; search?: string } = {},
    ) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 50))
      if (params.category) search.set('category', params.category)
      if (params.lifecycle_status) search.set('lifecycle_status', params.lifecycle_status)
      if (params.sensor_type) search.set('sensor_type', params.sensor_type)
      if (params.measurement_type) search.set('measurement_type', params.measurement_type)
      if (params.search) search.set('search', params.search)
      return request<Page<Sensor>>(`/sensors?${search.toString()}`)
    },
    get: (id: string) => request<Sensor>(`/sensors/${id}`),
    create: (payload: Record<string, unknown>) =>
      request<Sensor>('/sensors', { method: 'POST', body: JSON.stringify(payload) }),
    update: (id: string, payload: Record<string, unknown>) =>
      request<Sensor>(`/sensors/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
    statusHistory: (id: string) => request<AuditRecord[]>(`/sensors/${id}/status-history`),
    transitionLifecycle: (id: string, new_status: string, note?: string) =>
      request<Sensor>(`/sensors/${id}/lifecycle`, { method: 'POST', body: JSON.stringify({ new_status, note }) }),
    retire: (id: string) => request<Sensor>(`/sensors/${id}/retire`, { method: 'POST' }),
  },
  events: {
    list: (params: { page?: number; page_size?: number; event_type?: string; priority?: string; source_id?: string; data_origin?: string; q?: string } = {}) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.event_type) search.set('event_type', params.event_type)
      if (params.priority) search.set('priority', params.priority)
      if (params.source_id) search.set('source_id', params.source_id)
      if (params.data_origin) search.set('data_origin', params.data_origin)
      if (params.q?.trim()) search.set('q', params.q.trim())
      return request<Page<AegisEvent>>(`/events?${search.toString()}`)
    },
    get: (id: string) => request<AegisEvent>(`/events/${id}`),
    rawRecord: (id: string) => request<RawRecord>(`/events/${id}/raw-record`),
    correlations: (id: string) => request<EventCorrelation[]>(`/events/${id}/correlations`),
    // A bearer-token-protected download -- a plain <a href> can't carry
    // the Authorization header, so this fetches the bytes itself and
    // hands the browser a local blob URL to save.
    exportDownload: async (params: { event_type?: string; source_id?: string; priority?: string; data_origin?: string; q?: string; format?: 'csv' | 'json' } = {}) => {
      const search = new URLSearchParams()
      search.set('format', params.format ?? 'csv')
      if (params.event_type) search.set('event_type', params.event_type)
      if (params.source_id) search.set('source_id', params.source_id)
      if (params.priority) search.set('priority', params.priority)
      if (params.data_origin) search.set('data_origin', params.data_origin)
      if (params.q?.trim()) search.set('q', params.q.trim())

      const headers = new Headers()
      if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
      const response = await fetch(`${API_BASE}/events/export?${search.toString()}`, { headers })
      if (!response.ok) {
        let detail = `Export failed with status ${response.status}`
        try {
          const body = await response.json()
          if (typeof body.detail === 'string') detail = body.detail
        } catch {
          // no JSON body -- keep the generic message
        }
        throw new ApiError(response.status, detail, null)
      }
      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = params.format === 'json' ? 'events_export.json' : 'events_export.csv'
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      URL.revokeObjectURL(url)
    },
  },
  observations: {
    list: (
      params: { page?: number; page_size?: number; sensor_id?: string; measurement_type?: string; validation_status?: string; since?: string; until?: string } = {},
    ) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.sensor_id) search.set('sensor_id', params.sensor_id)
      if (params.measurement_type) search.set('measurement_type', params.measurement_type)
      if (params.validation_status) search.set('validation_status', params.validation_status)
      if (params.since) search.set('since', params.since)
      if (params.until) search.set('until', params.until)
      return request<Page<Observation>>(`/observations?${search.toString()}`)
    },
    get: (id: string) => request<Observation>(`/observations/${id}`),
  },
  // --- Multi-sensor data platform ---------------------------
  sensorIngestion: {
    submitSynthetic: (payload: {
      source_id: string
      sensor_id: string
      measurement_type: string
      unit?: string
      count?: number
      seed?: number
      base_value?: number
      noise_amplitude?: number
      interval_seconds?: number
      start_at?: string
      value_overrides?: Record<string, number>
      skip_indices?: number[]
    }) => request<IngestionJob>('/sensor-ingestion/synthetic-batches', { method: 'POST', body: JSON.stringify(payload) }),
    submitFile: (sourceId: string, format: 'json' | 'csv', file: File) => {
      const form = new FormData()
      form.set('source_id', sourceId)
      form.set('format', format)
      form.set('file', file)
      return request<IngestionJob>('/sensor-ingestion/batches', { method: 'POST', body: form })
    },
    list: (params: { page?: number; page_size?: number; source_id?: string } = {}) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.source_id) search.set('source_id', params.source_id)
      return request<Page<IngestionJob>>(`/sensor-ingestion/batches?${search.toString()}`)
    },
    get: (id: string) => request<IngestionJob>(`/sensor-ingestion/batches/${id}`),
    records: (id: string, params: { page?: number; page_size?: number; validation_status?: string } = {}) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.validation_status) search.set('validation_status', params.validation_status)
      return request<Page<SensorRawRecord>>(`/sensor-ingestion/batches/${id}/records?${search.toString()}`)
    },
    retry: (id: string) => request<IngestionJob>(`/sensor-ingestion/batches/${id}/retry`, { method: 'POST' }),
  },
  sensorAnalytics: {
    timeseries: (sensorId: string, params: { measurement_type: string; since?: string; until?: string; max_points?: number }) => {
      const search = new URLSearchParams()
      search.set('measurement_type', params.measurement_type)
      if (params.since) search.set('since', params.since)
      if (params.until) search.set('until', params.until)
      if (params.max_points) search.set('max_points', String(params.max_points))
      return request<TimeSeriesResponse>(`/sensor-analytics/sensors/${sensorId}/timeseries?${search.toString()}`)
    },
    statistics: (sensorId: string, params: { measurement_type: string; since?: string; until?: string }) => {
      const search = new URLSearchParams()
      search.set('measurement_type', params.measurement_type)
      if (params.since) search.set('since', params.since)
      if (params.until) search.set('until', params.until)
      return request<DescriptiveStatistics>(`/sensor-analytics/sensors/${sensorId}/statistics?${search.toString()}`)
    },
    health: (sensorId: string) => request<SensorHealth>(`/sensor-analytics/sensors/${sensorId}/health`),
    recomputeHealth: (sensorId: string) => request<SensorHealth>(`/sensor-analytics/sensors/${sensorId}/health/recompute`, { method: 'POST' }),
    runAnomalyChecks: (sensor_id: string, measurement_type: string) =>
      request<AnomalyRunResult>('/sensor-analytics/anomalies/run', { method: 'POST', body: JSON.stringify({ sensor_id, measurement_type }) }),
    listAnomalies: (
      params: { page?: number; page_size?: number; sensor_id?: string; measurement_type?: string; review_status?: string; category?: string } = {},
    ) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.sensor_id) search.set('sensor_id', params.sensor_id)
      if (params.measurement_type) search.set('measurement_type', params.measurement_type)
      if (params.review_status) search.set('review_status', params.review_status)
      if (params.category) search.set('category', params.category)
      return request<Page<ObservationAnomaly>>(`/sensor-analytics/anomalies?${search.toString()}`)
    },
    getAnomaly: (id: string) => request<ObservationAnomaly>(`/sensor-analytics/anomalies/${id}`),
    reviewAnomaly: (id: string, review_status: string, review_note?: string) =>
      request<ObservationAnomaly>(`/sensor-analytics/anomalies/${id}/review`, { method: 'POST', body: JSON.stringify({ review_status, review_note }) }),
  },
  crossSourceComparison: {
    compare: (observation_a_id: string, observation_b_id: string, tolerance?: number) =>
      request<CrossSourceComparison>('/cross-source-comparison/compare', { method: 'POST', body: JSON.stringify({ observation_a_id, observation_b_id, tolerance }) }),
    createLink: (observation_a_id: string, observation_b_id: string, tolerance?: number) =>
      request<EvidenceRelationship>('/cross-source-comparison/links', { method: 'POST', body: JSON.stringify({ observation_a_id, observation_b_id, tolerance }) }),
  },
  investigations: {
    list: (page = 1, pageSize = 20, status?: string) => {
      const search = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
      if (status) search.set('status', status)
      return request<Page<Investigation>>(`/investigations?${search.toString()}`)
    },
    get: (id: string) => request<Investigation>(`/investigations/${id}`),
    create: (payload: { title: string; description?: string; priority?: string }) =>
      request<Investigation>('/investigations', { method: 'POST', body: JSON.stringify(payload) }),
    update: (id: string, payload: Record<string, unknown>) =>
      request<Investigation>(`/investigations/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  },
  /** Source registry and attribution, ICD 203 tradecraft reviews, and the cross-case actor index. */
  intelSources: {
    list: () => request<IntelSource[]>('/intel-sources'),
    get: (id: string) => request<IntelSourceDetail>(`/intel-sources/${id}`),
    create: (body: { codename: string; kind: string; description?: string; stated_reliability?: string | null; handler_user_id?: string | null }) =>
      request<IntelSourceDetail>('/intel-sources', { method: 'POST', body: JSON.stringify(body) }),
    update: (id: string, body: Partial<{ codename: string; kind: string; status: string; description: string; stated_reliability: string | null; handler_user_id: string | null }>) =>
      request<IntelSourceDetail>(`/intel-sources/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    remove: (id: string) => request<void>(`/intel-sources/${id}`, { method: 'DELETE' }),
    ofEvidence: (evidenceId: string) => request<{ source: SourceRef | null }>(`/evidence/${evidenceId}/intel-source`),
    attribute: (evidenceId: string, sourceId: string | null) =>
      request<{ source: SourceRef | null }>(`/evidence/${evidenceId}/intel-source`, { method: 'PUT', body: JSON.stringify({ source_id: sourceId }) }),
    review: (investigationId: string) => request<TradecraftOverview>(`/investigations/${investigationId}/tradecraft-review`),
    addReview: (investigationId: string, body: { ratings: Record<string, { rating: string; comment: string }>; summary: string }) =>
      request<TradecraftOverview>(`/investigations/${investigationId}/tradecraft-review`, { method: 'POST', body: JSON.stringify(body) }),
    actors: (q = '') => request<ActorIndex>(`/actors${q ? `?q=${encodeURIComponent(q)}` : ''}`),
    actorTimeline: (name: string) => request<ActorTimeline>(`/actors/timeline?name=${encodeURIComponent(name)}`),
  },
  /** Key judgments and calibration, the case chronology, and collection plans. */
  tradecraft: {
    judgments: (investigationId: string) => request<KeyJudgment[]>(`/investigations/${investigationId}/judgments`),
    createJudgment: (investigationId: string, body: { statement: string; probability: number; confidence: string; resolve_by?: string | null }) =>
      request<KeyJudgment>(`/investigations/${investigationId}/judgments`, { method: 'POST', body: JSON.stringify(body) }),
    reviseJudgment: (investigationId: string, id: string, body: Partial<{ statement: string; probability: number; confidence: string; resolve_by: string; clear_resolve_by: boolean; reason: string }>) =>
      request<KeyJudgment>(`/investigations/${investigationId}/judgments/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    resolveJudgment: (investigationId: string, id: string, body: { outcome: boolean; note: string }) =>
      request<KeyJudgment>(`/investigations/${investigationId}/judgments/${id}/resolve`, { method: 'POST', body: JSON.stringify(body) }),
    withdrawJudgment: (investigationId: string, id: string, reason: string) =>
      request<KeyJudgment>(`/investigations/${investigationId}/judgments/${id}/withdraw`, { method: 'POST', body: JSON.stringify({ reason }) }),
    calibration: () => request<CalibrationReport>('/judgments/calibration'),
    awaiting: () => request<AwaitingJudgment[]>('/judgments/awaiting'),
    chronology: (investigationId: string) => request<Chronology>(`/investigations/${investigationId}/chronology`),
    addEntry: (investigationId: string, body: { title: string; detail?: string; starts_at: string; ends_at?: string | null; certainty: string; actors: string[]; location: string; evidence_id?: string | null }) =>
      request<Chronology>(`/investigations/${investigationId}/chronology`, { method: 'POST', body: JSON.stringify(body) }),
    updateEntry: (investigationId: string, id: string, body: Record<string, unknown>) =>
      request<Chronology>(`/investigations/${investigationId}/chronology/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    deleteEntry: (investigationId: string, id: string) =>
      request<Chronology>(`/investigations/${investigationId}/chronology/${id}`, { method: 'DELETE' }),
    collection: () => request<CollectionMatrix>('/collection'),
    requirementCollection: (requirementId: string) => request<CollectionTask[]>(`/collection/requirements/${requirementId}`),
    addCollection: (body: { requirement_id: string; title: string; source_type: string; assigned_user_id?: string | null; due_date?: string | null; investigation_id?: string | null }) =>
      request<CollectionTask>('/collection', { method: 'POST', body: JSON.stringify(body) }),
    updateCollection: (id: string, body: Partial<{ title: string; source_type: string; status: string; assigned_user_id: string | null; due_date: string | null; result: string }>) =>
      request<CollectionTask>(`/collection/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    deleteCollection: (id: string) => request<void>(`/collection/${id}`, { method: 'DELETE' }),
  },
  /** Argument maps on a case, and pattern-of-life grids for a case or an actor. */
  arguments: {
    map: (investigationId: string) => request<ArgumentMapData>(`/investigations/${investigationId}/argument-map`),
    add: (investigationId: string, body: { kind: string; parent_id?: string | null; text?: string; evidence_id?: string | null; strength?: number }) =>
      request<ArgumentMapData>(`/investigations/${investigationId}/argument-map`, { method: 'POST', body: JSON.stringify(body) }),
    update: (investigationId: string, nodeId: string, body: { text?: string; strength?: number }) =>
      request<ArgumentMapData>(`/investigations/${investigationId}/argument-map/${nodeId}`, { method: 'PATCH', body: JSON.stringify(body) }),
    remove: (investigationId: string, nodeId: string) => request<ArgumentMapData>(`/investigations/${investigationId}/argument-map/${nodeId}`, { method: 'DELETE' }),
    casePattern: (investigationId: string, tzOffset: number, actor?: string) =>
      request<PatternOfLife>(`/investigations/${investigationId}/pattern-of-life?tz_offset=${tzOffset}${actor ? `&actor=${encodeURIComponent(actor)}` : ''}`),
    actorPattern: (name: string, tzOffset: number) => request<PatternOfLife>(`/actors/pattern-of-life?name=${encodeURIComponent(name)}&tz_offset=${tzOffset}`),
  },
  /** Bayesian evidence ledgers on key judgments, and reporting chains between evidence items. */
  chains: {
    ledger: (investigationId: string, judgmentId: string) => request<BayesLedger>(`/investigations/${investigationId}/judgments/${judgmentId}/bayes`),
    addEntry: (investigationId: string, judgmentId: string, body: { label?: string; evidence_id?: string | null; p_if_true: number; p_if_false: number; note?: string }) =>
      request<BayesLedger>(`/investigations/${investigationId}/judgments/${judgmentId}/bayes`, { method: 'POST', body: JSON.stringify(body) }),
    deleteEntry: (investigationId: string, judgmentId: string, entryId: string) =>
      request<BayesLedger>(`/investigations/${investigationId}/judgments/${judgmentId}/bayes/${entryId}`, { method: 'DELETE' }),
    reporting: (investigationId: string) => request<ReportingChains>(`/investigations/${investigationId}/reporting-chains`),
    linksOf: (evidenceId: string) => request<EvidenceReportingLinks>(`/evidence/${evidenceId}/reporting-links`),
    link: (evidenceId: string, body: { source_evidence_id: string; relation: string; note?: string }) =>
      request<EvidenceReportingLinks>(`/evidence/${evidenceId}/reporting-links`, { method: 'POST', body: JSON.stringify(body) }),
    unlink: (evidenceId: string, linkId: string) => request<EvidenceReportingLinks>(`/evidence/${evidenceId}/reporting-links/${linkId}`, { method: 'DELETE' }),
  },
  /** Foresight on a case: the pre-mortem and alternative futures matrices. */
  foresight: {
    premortem: (investigationId: string) => request<Premortem>(`/investigations/${investigationId}/premortem`),
    addCause: (investigationId: string, body: { text: string; category: string; likelihood: number; impact: number; mitigation?: string; signpost?: string }) =>
      request<Premortem>(`/investigations/${investigationId}/premortem`, { method: 'POST', body: JSON.stringify(body) }),
    updateCause: (investigationId: string, id: string, body: Partial<{ text: string; category: string; likelihood: number; impact: number; mitigation: string; signpost: string; status: string }>) =>
      request<Premortem>(`/investigations/${investigationId}/premortem/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    deleteCause: (investigationId: string, id: string) => request<Premortem>(`/investigations/${investigationId}/premortem/${id}`, { method: 'DELETE' }),
    watchCause: (investigationId: string, id: string, body: { problem_id: string; weight: number }) =>
      request<Premortem>(`/investigations/${investigationId}/premortem/${id}/watch`, { method: 'POST', body: JSON.stringify(body) }),
    matrices: (investigationId: string) => request<ScenarioMatrix[]>(`/investigations/${investigationId}/scenarios`),
    createMatrix: (investigationId: string, body: { focal_question: string; x: ScenarioAxis; y: ScenarioAxis; quadrants?: Partial<Record<string, ScenarioFuture>> }) =>
      request<ScenarioMatrix>(`/investigations/${investigationId}/scenarios`, { method: 'POST', body: JSON.stringify(body) }),
    updateMatrix: (investigationId: string, id: string, body: Partial<{ focal_question: string; x: ScenarioAxis; y: ScenarioAxis; quadrants: Partial<Record<string, ScenarioFuture>> }>) =>
      request<ScenarioMatrix>(`/investigations/${investigationId}/scenarios/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    addPosition: (investigationId: string, id: string, body: { x: number; y: number; note: string }) =>
      request<ScenarioMatrix>(`/investigations/${investigationId}/scenarios/${id}/position`, { method: 'POST', body: JSON.stringify(body) }),
    deleteMatrix: (investigationId: string, id: string) => request<void>(`/investigations/${investigationId}/scenarios/${id}`, { method: 'DELETE' }),
  },
  /** Deception checks on a case, and finished intelligence products with coordination and dissent. */
  products: {
    deception: (investigationId: string) => request<DeceptionOverview>(`/investigations/${investigationId}/deception-check`),
    addDeception: (investigationId: string, body: { answers: Record<string, { answer: string; note: string }>; summary: string }) =>
      request<DeceptionOverview>(`/investigations/${investigationId}/deception-check`, { method: 'POST', body: JSON.stringify(body) }),
    list: (params: { status?: string; investigation_id?: string } = {}) => {
      const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v) as [string, string][]).toString()
      return request<IntelProduct[]>(`/products${q ? `?${q}` : ''}`)
    },
    get: (id: string) => request<IntelProduct>(`/products/${id}`),
    create: (body: { investigation_id: string; title: string; bluf?: string; body?: string; marking?: string; judgment_ids?: string[] }) =>
      request<IntelProduct>('/products', { method: 'POST', body: JSON.stringify(body) }),
    update: (id: string, body: Partial<{ title: string; bluf: string; body: string; marking: string; judgment_ids: string[] }>) =>
      request<IntelProduct>(`/products/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    remove: (id: string) => request<void>(`/products/${id}`, { method: 'DELETE' }),
    coordinate: (id: string, userIds: string[]) =>
      request<IntelProduct>(`/products/${id}/coordination`, { method: 'POST', body: JSON.stringify({ user_ids: userIds }) }),
    respond: (id: string, body: { position: string; comment: string }) =>
      request<IntelProduct>(`/products/${id}/respond`, { method: 'POST', body: JSON.stringify(body) }),
    publish: (id: string) => request<IntelProduct>(`/products/${id}/publish`, { method: 'POST' }),
    withdraw: (id: string, reason: string) => request<IntelProduct>(`/products/${id}/withdraw`, { method: 'POST', body: JSON.stringify({ reason }) }),
    exportMarkdown: (id: string) => requestText(`/products/${id}/export`),
  },
  /** Indicators & warnings, intelligence requirements, case briefing with redaction, and case comparison. */
  intel: {
    problems: () => request<WarningProblemSummary[]>('/warnings'),
    problem: (id: string) => request<WarningProblemDetail>(`/warnings/${id}`),
    createProblem: (body: { title: string; description?: string }) =>
      request<WarningProblemDetail>('/warnings', { method: 'POST', body: JSON.stringify(body) }),
    updateProblem: (id: string, body: { title?: string; description?: string }) =>
      request<WarningProblemDetail>(`/warnings/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    deleteProblem: (id: string) => request<void>(`/warnings/${id}`, { method: 'DELETE' }),
    addIndicator: (id: string, body: { title: string; description?: string; weight: number; status?: string; investigation_id?: string | null }) =>
      request<WarningProblemDetail>(`/warnings/${id}/indicators`, { method: 'POST', body: JSON.stringify(body) }),
    updateIndicator: (id: string, indicatorId: string, body: { title?: string; description?: string; weight?: number; investigation_id?: string | null }) =>
      request<WarningProblemDetail>(`/warnings/${id}/indicators/${indicatorId}`, { method: 'PATCH', body: JSON.stringify(body) }),
    setIndicatorStatus: (id: string, indicatorId: string, body: { status: string; note?: string }) =>
      request<WarningProblemDetail>(`/warnings/${id}/indicators/${indicatorId}/status`, { method: 'PUT', body: JSON.stringify(body) }),
    deleteIndicator: (id: string, indicatorId: string) =>
      request<WarningProblemDetail>(`/warnings/${id}/indicators/${indicatorId}`, { method: 'DELETE' }),
    requirements: () => request<IntelRequirement[]>('/requirements'),
    createRequirement: (body: { code?: string; question: string; priority: number; ltiov?: string | null; owner_user_id?: string | null }) =>
      request<IntelRequirement>('/requirements', { method: 'POST', body: JSON.stringify(body) }),
    updateRequirement: (id: string, body: Partial<{ question: string; priority: number; ltiov: string | null; owner_user_id: string | null; status: string; answer: string }>) =>
      request<IntelRequirement>(`/requirements/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    deleteRequirement: (id: string) => request<void>(`/requirements/${id}`, { method: 'DELETE' }),
    linkRequirement: (id: string, investigationId: string) =>
      request<IntelRequirement>(`/requirements/${id}/links`, { method: 'POST', body: JSON.stringify({ investigation_id: investigationId }) }),
    unlinkRequirement: (id: string, investigationId: string) =>
      request<IntelRequirement>(`/requirements/${id}/links/${investigationId}`, { method: 'DELETE' }),
    caseRequirements: (investigationId: string) => request<CaseRequirement[]>(`/investigations/${investigationId}/requirements`),
    briefing: (investigationId: string) => request<CaseBriefing>(`/investigations/${investigationId}/briefing`),
    redactBriefing: (investigationId: string, body: { categories: string[]; terms: string[]; export: boolean }) =>
      request<RedactResult>(`/investigations/${investigationId}/briefing/redact`, { method: 'POST', body: JSON.stringify(body) }),
    compare: (ids: string[]) => request<CaseComparison>(`/investigations/compare?ids=${encodeURIComponent(ids.join(','))}`),
  },
  /** Decision log, handover briefs, case health, the stale-case radar and the workload view. */
  continuity: {
    decisions: (id: string) => request<CaseDecision[]>(`/investigations/${id}/decisions`),
    recordDecision: (id: string, body: { title: string; decision: string; rationale?: string; alternatives?: string; supersedes_id?: string | null }) =>
      request<CaseDecision>(`/investigations/${id}/decisions`, { method: 'POST', body: JSON.stringify(body) }),
    reverseDecision: (id: string, decisionId: string, reason: string) =>
      request<CaseDecision>(`/investigations/${id}/decisions/${decisionId}/reverse`, { method: 'POST', body: JSON.stringify({ reason }) }),
    handovers: (id: string) => request<CaseHandover[]>(`/investigations/${id}/handovers`),
    createHandover: (id: string, body: { to_user_id: string; summary: string; next_steps?: string; open_questions?: string; risks?: string; reassign: boolean }) =>
      request<CaseHandover>(`/investigations/${id}/handovers`, { method: 'POST', body: JSON.stringify(body) }),
    acknowledgeHandover: (id: string, handoverId: string, note: string) =>
      request<CaseHandover>(`/investigations/${id}/handovers/${handoverId}/acknowledge`, { method: 'POST', body: JSON.stringify({ note }) }),
    cancelHandover: (id: string, handoverId: string) =>
      request<CaseHandover>(`/investigations/${id}/handovers/${handoverId}/cancel`, { method: 'POST' }),
    pendingHandovers: () => request<PendingHandover[]>('/handovers/pending'),
    health: (id: string) => request<CaseHealth>(`/investigations/${id}/health`),
    stale: (days: number, mine: boolean) => request<StaleReport>(`/investigations/stale?days=${days}${mine ? '&mine=true' : ''}`),
    workload: () => request<WorkloadReport>('/investigations/workload'),
  },
  /** Structured analytic techniques on an investigation (ACH, key assumptions, challenges) and the wording check. */
  analysis: {
    matrix: (id: string) => request<AchMatrix>(`/investigations/${id}/ach`),
    addHypothesis: (id: string, body: { title: string; description?: string }) =>
      request<AchMatrix>(`/investigations/${id}/ach/hypotheses`, { method: 'POST', body: JSON.stringify(body) }),
    updateHypothesis: (id: string, hypothesisId: string, body: { title?: string; description?: string; status?: string }) =>
      request<AchMatrix>(`/investigations/${id}/ach/hypotheses/${hypothesisId}`, { method: 'PATCH', body: JSON.stringify(body) }),
    deleteHypothesis: (id: string, hypothesisId: string) =>
      request<AchMatrix>(`/investigations/${id}/ach/hypotheses/${hypothesisId}`, { method: 'DELETE' }),
    addItem: (id: string, body: { label: string; evidence_id?: string | null; weight: AchWeight }) =>
      request<AchMatrix>(`/investigations/${id}/ach/items`, { method: 'POST', body: JSON.stringify(body) }),
    updateItem: (id: string, itemId: string, body: { label?: string; weight?: AchWeight }) =>
      request<AchMatrix>(`/investigations/${id}/ach/items/${itemId}`, { method: 'PATCH', body: JSON.stringify(body) }),
    deleteItem: (id: string, itemId: string) => request<AchMatrix>(`/investigations/${id}/ach/items/${itemId}`, { method: 'DELETE' }),
    setRating: (id: string, body: { item_id: string; hypothesis_id: string; rating: AchRating | null }) =>
      request<AchMatrix>(`/investigations/${id}/ach/ratings`, { method: 'PUT', body: JSON.stringify(body) }),
    assumptions: (id: string) => request<KeyAssumption[]>(`/investigations/${id}/assumptions`),
    addAssumption: (id: string, body: { statement: string; status: string; basis?: string; wrong_if?: string; hypothesis_id?: string | null }) =>
      request<KeyAssumption>(`/investigations/${id}/assumptions`, { method: 'POST', body: JSON.stringify(body) }),
    updateAssumption: (id: string, assumptionId: string, body: Partial<Pick<KeyAssumption, 'statement' | 'status' | 'basis' | 'wrong_if' | 'hypothesis_id'>>) =>
      request<KeyAssumption>(`/investigations/${id}/assumptions/${assumptionId}`, { method: 'PATCH', body: JSON.stringify(body) }),
    deleteAssumption: (id: string, assumptionId: string) =>
      request<void>(`/investigations/${id}/assumptions/${assumptionId}`, { method: 'DELETE' }),
    challenges: (id: string) => request<AnalyticChallenge[]>(`/investigations/${id}/challenges`),
    raiseChallenge: (id: string, body: { target_type: string; target_id?: string | null; body: string }) =>
      request<AnalyticChallenge>(`/investigations/${id}/challenges`, { method: 'POST', body: JSON.stringify(body) }),
    respondChallenge: (id: string, challengeId: string, body: { response: string; outcome: 'accepted' | 'rebutted' }) =>
      request<AnalyticChallenge>(`/investigations/${id}/challenges/${challengeId}/respond`, { method: 'POST', body: JSON.stringify(body) }),
    withdrawChallenge: (id: string, challengeId: string) =>
      request<AnalyticChallenge>(`/investigations/${id}/challenges/${challengeId}/withdraw`, { method: 'POST' }),
    checkWording: (body: { text: string; stated_confidence?: string }) =>
      request<WordingResult>('/analysis/estimative-language', { method: 'POST', body: JSON.stringify(body) }),
  },
  workspace: {
    list: (params: { page?: number; pageSize?: number; status?: string; priority?: string; q?: string; tag?: string; sortBy?: string; sortDir?: string; includeArchived?: boolean; assignedUserId?: string; reviewerUserId?: string; followedByMe?: boolean }) => {
      const search = new URLSearchParams({ page: String(params.page ?? 1), page_size: String(params.pageSize ?? 20) })
      if (params.status) search.set('status', params.status)
      if (params.priority) search.set('priority', params.priority)
      if (params.q) search.set('q', params.q)
      if (params.tag) search.set('tag', params.tag)
      if (params.sortBy) search.set('sort_by', params.sortBy)
      if (params.sortDir) search.set('sort_dir', params.sortDir)
      if (params.includeArchived) search.set('include_archived', 'true')
      if (params.assignedUserId) search.set('assigned_user_id', params.assignedUserId)
      if (params.reviewerUserId) search.set('reviewer_user_id', params.reviewerUserId)
      if (params.followedByMe) search.set('followed_by_me', 'true')
      return request<Page<WorkspaceInvestigation>>(`/investigations?${search.toString()}`)
    },
    get: (id: string) => request<WorkspaceInvestigation>(`/investigations/${id}`),
    create: (payload: { title: string; description?: string; priority?: string; purpose?: string; tags?: string[]; is_restricted?: boolean; initial_status?: string; due_date?: string; template?: string }) =>
      request<WorkspaceInvestigation>('/investigations', { method: 'POST', body: JSON.stringify(payload) }),
    relations: (id: string) => request<RelationList>(`/investigations/${id}/relations`),
    addRelation: (id: string, payload: { to_investigation_id: string; kind: string; note?: string }) =>
      request<InvestigationRelation>(`/investigations/${id}/relations`, { method: 'POST', body: JSON.stringify(payload) }),
    removeRelation: (id: string, relationId: string) => request<void>(`/investigations/${id}/relations/${relationId}`, { method: 'DELETE' }),
    followUp: (id: string, payload: { title?: string; copy_open_tasks: boolean }) =>
      request<WorkspaceInvestigation>(`/investigations/${id}/follow-up`, { method: 'POST', body: JSON.stringify(payload) }),
    pinNote: (id: string, noteId: string) => request<InvestigationNote>(`/investigations/${id}/notes/${noteId}/pin`, { method: 'PUT' }),
    unpinNote: (id: string, noteId: string) => request<InvestigationNote>(`/investigations/${id}/notes/${noteId}/pin`, { method: 'DELETE' }),
    taskProgress: (ids: string[]) =>
      request<Record<string, TaskProgress>>(`/investigations/task-progress?ids=${encodeURIComponent(ids.join(','))}`),
    calendar: (start: string, end: string, mine: boolean) =>
      request<CalendarItem[]>(`/investigations/calendar?start=${start}&end=${end}${mine ? '&mine=true' : ''}`),
    casePolicy: () => request<CasePolicy>('/organization/case-policy'),
    evidenceGrade: (evidenceId: string) => request<EvidenceGrade>(`/evidence/${evidenceId}/grade`),
    setEvidenceGrade: (evidenceId: string, body: { source_reliability: string | null; info_credibility: string | null }) =>
      request<EvidenceGrade>(`/evidence/${evidenceId}/grade`, { method: 'PUT', body: JSON.stringify(body) }),
    updateCasePolicy: (body: CasePolicy) => request<CasePolicy>('/organization/case-policy', { method: 'PUT', body: JSON.stringify(body) }),
    /** The list as CSV with the given address filters (bearer-protected, so fetched and saved as a blob). */
    exportListCsv: async (search: string): Promise<{ truncated: boolean }> => {
      const { text, filename, truncated } = await requestCsv(`/investigations/export.csv${search ? `?${search}` : ''}`)
      const url = URL.createObjectURL(new Blob(['\ufeff', text], { type: 'text/csv;charset=utf-8' }))
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      link.click()
      URL.revokeObjectURL(url)
      return { truncated }
    },
    savedViews: (page: string) => request<SavedView[]>(`/saved-views?page=${encodeURIComponent(page)}`),
    saveView: (payload: { page: string; name: string; query: string }) =>
      request<SavedView>('/saved-views', { method: 'POST', body: JSON.stringify(payload) }),
    deleteView: (viewId: string) => request<void>(`/saved-views/${viewId}`, { method: 'DELETE' }),
    bulkUpdate: (payload: InvestigationBulkUpdate) =>
      request<InvestigationBulkResult>('/investigations/bulk-update', { method: 'POST', body: JSON.stringify(payload) }),
    setDueDate: (id: string, dueDate: string | null) =>
      request<WorkspaceInvestigation>(`/investigations/${id}`, { method: 'PATCH', body: JSON.stringify({ due_date: dueDate }) }),
    dashboard: () => request<WorkspaceDashboardSummary>('/investigation-dashboard/summary'),
    transition: (id: string, to_status: string, reason?: string) =>
      request<WorkspaceInvestigation>(`/investigations/${id}/transition`, { method: 'POST', body: JSON.stringify({ to_status, reason }) }),
    statusHistory: (id: string) => request<StatusHistoryEntry[]>(`/investigations/${id}/status-history`),
    members: (id: string) => request<InvestigationMember[]>(`/investigations/${id}/members`),
    addMember: (id: string, user_id: string, role: string) =>
      request<InvestigationMember>(`/investigations/${id}/members`, { method: 'POST', body: JSON.stringify({ user_id, role }) }),
    removeMember: (id: string, userId: string) => request<void>(`/investigations/${id}/members/${userId}`, { method: 'DELETE' }),
    tasks: (id: string) => request<InvestigationTask[]>(`/investigations/${id}/tasks`),
    templates: () => request<InvestigationTemplate[]>('/investigations/templates'),
    createTemplate: (payload: InvestigationTemplateInput) =>
      request<InvestigationTemplate>('/investigations/templates', { method: 'POST', body: JSON.stringify(payload) }),
    updateTemplate: (templateId: string, payload: Partial<InvestigationTemplateInput>) =>
      request<InvestigationTemplate>(`/investigations/templates/${templateId}`, { method: 'PATCH', body: JSON.stringify(payload) }),
    deleteTemplate: (templateId: string) => request<void>(`/investigations/templates/${templateId}`, { method: 'DELETE' }),
    createTask: (id: string, payload: { title: string; assignee_user_id?: string; due_date?: string }) =>
      request<InvestigationTask>(`/investigations/${id}/tasks`, { method: 'POST', body: JSON.stringify(payload) }),
    updateTask: (id: string, taskId: string, payload: { title?: string; assignee_user_id?: string | null; due_date?: string | null; done?: boolean }) =>
      request<InvestigationTask>(`/investigations/${id}/tasks/${taskId}`, { method: 'PATCH', body: JSON.stringify(payload) }),
    deleteTask: (id: string, taskId: string) => request<void>(`/investigations/${id}/tasks/${taskId}`, { method: 'DELETE' }),
    links: (id: string) => request<InvestigationLink[]>(`/investigations/${id}/links`),
    addLink: (id: string, record_type: string, record_id: string, note?: string) =>
      request<InvestigationLink>(`/investigations/${id}/links`, { method: 'POST', body: JSON.stringify({ record_type, record_id, note }) }),
    removeLink: (id: string, linkId: string) => request<void>(`/investigations/${id}/links/${linkId}`, { method: 'DELETE' }),
    evidence: (id: string) => request<EvidenceDetail[]>(`/investigations/${id}/evidence`),
    registerEvidence: (id: string, payload: RegisterEvidencePayload) =>
      request<RegisterEvidenceResult>(`/investigations/${id}/evidence`, { method: 'POST', body: JSON.stringify(payload) }),
    provenance: (evidenceId: string) => request<Provenance>(`/evidence/${evidenceId}/provenance`),
    integrityChecks: (evidenceId: string) => request<IntegrityCheck[]>(`/evidence/${evidenceId}/integrity-checks`),
    verifyIntegrity: (evidenceId: string) => request<IntegrityCheck>(`/evidence/${evidenceId}/verify-integrity`, { method: 'POST' }),
    setEvidenceReview: (evidenceId: string, review_status: string, note?: string) =>
      request<EvidenceDetail>(`/evidence/${evidenceId}/review-status`, { method: 'POST', body: JSON.stringify({ review_status, note }) }),
    timeline: (id: string, q: TimelineQuery) => {
      const search = new URLSearchParams({ page: String(q.page ?? 1), page_size: String(q.page_size ?? 50) })
      if (q.start) search.set('start', q.start)
      if (q.end) search.set('end', q.end)
      q.record_type?.forEach((t) => search.append('record_type', t))
      q.time_kind?.forEach((t) => search.append('time_kind', t))
      return request<TimelinePage>(`/investigations/${id}/timeline?${search.toString()}`)
    },
    search: (id: string, q: SearchQuery) => {
      const search = new URLSearchParams({ page: String(q.page ?? 1) })
      if (q.q) search.set('q', q.q)
      if (q.data_quality) search.set('data_quality', q.data_quality)
      if (q.evidence_status) search.set('evidence_status', q.evidence_status)
      if (q.tag) search.set('tag', q.tag)
      if (q.start) search.set('start', q.start)
      if (q.end) search.set('end', q.end)
      q.record_type?.forEach((t) => search.append('record_type', t))
      return request<SearchPage>(`/investigations/${id}/search?${search.toString()}`)
    },
    relationships: (id: string) => request<RelationshipsResult>(`/investigations/${id}/relationships`),
    notes: (id: string, evidenceId?: string) =>
      request<InvestigationNote[]>(`/investigations/${id}/notes${evidenceId ? `?evidence_id=${encodeURIComponent(evidenceId)}` : ''}`),
    noteKinds: (id: string) => request<NoteKindInfo[]>(`/investigations/${id}/note-kinds`),
    mentionable: (id: string) => request<MentionableUser[]>(`/investigations/${id}/mentionable`),
    myWork: () => request<MyWork>('/investigations/my-work'),
    followState: (id: string) => request<FollowState>(`/investigations/${id}/follow`),
    setFollowing: (id: string, following: boolean) =>
      request<FollowState>(`/investigations/${id}/follow`, { method: following ? 'PUT' : 'DELETE' }),
    createNote: (id: string, payload: { body: string; note_kind: string; tags?: string[]; evidence_id?: string; parent_note_id?: string; assignee_user_id?: string }) =>
      request<InvestigationNote>(`/investigations/${id}/notes`, { method: 'POST', body: JSON.stringify(payload) }),
    updateNote: (id: string, noteId: string, payload: { expected_version: number; body?: string; resolution_status?: string; change_summary?: string }) =>
      request<InvestigationNote>(`/investigations/${id}/notes/${noteId}`, { method: 'PATCH', body: JSON.stringify(payload) }),
    noteRevisions: (id: string, noteId: string) => request<NoteRevision[]>(`/investigations/${id}/notes/${noteId}/revisions`),
    audit: (id: string) => request<InvestigationAuditEntry[]>(`/investigations/${id}/audit`),
    // Bearer-token-protected download (same blob pattern as the events export).
    exportReport: async (id: string, format: 'json' | 'zip', includeMedia: boolean): Promise<void> => {
      const headers = new Headers()
      if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
      const response = await fetch(`${API_BASE}/investigations/${id}/export?format=${format}&include_media=${includeMedia}`, { method: 'POST', headers })
      if (!response.ok) {
        let detail = `Export failed with status ${response.status}`
        try {
          detail = ((await response.json()) as { detail?: string }).detail ?? detail
        } catch {
          // keep the generic message
        }
        throw new ApiError(response.status, detail, null)
      }
      const blob = format === 'json' ? new Blob([JSON.stringify(await response.json(), null, 2)], { type: 'application/json' }) : await response.blob()
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `investigation-${id}.${format}`
      link.click()
      URL.revokeObjectURL(url)
    },
  },
  riskAssessments: {
    list: (page = 1, pageSize = 20, reviewStatus?: string) => {
      const search = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
      if (reviewStatus) search.set('human_review_status', reviewStatus)
      return request<Page<RiskAssessment>>(`/risk-assessments?${search.toString()}`)
    },
    review: (id: string, human_review_status: string, reviewer_notes?: string) =>
      request<RiskAssessment>(`/risk-assessments/${id}/review`, {
        method: 'POST',
        body: JSON.stringify({ human_review_status, reviewer_notes }),
      }),
  },
  ingestion: {
    list: (page = 1, pageSize = 20, sourceId?: string) => {
      const search = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
      if (sourceId) search.set('source_id', sourceId)
      return request<Page<IngestionJob>>(`/ingestion/jobs?${search.toString()}`)
    },
    get: (id: string) => request<IngestionJob>(`/ingestion/jobs/${id}`),
    upload: (sourceId: string, file: File) => {
      const form = new FormData()
      form.set('source_id', sourceId)
      form.set('file', file)
      return request<IngestionJob>('/ingestion/jobs', { method: 'POST', body: form })
    },
    rawRecords: (jobId: string, page = 1, pageSize = 20) =>
      request<Page<RawRecord>>(`/ingestion/jobs/${jobId}/raw-records?page=${page}&page_size=${pageSize}`),
    retry: (jobId: string) => request<IngestionJob>(`/ingestion/jobs/${jobId}/retry`, { method: 'POST' }),
  },
  dataQuality: {
    summary: (params: { source_id?: string; since?: string; until?: string } = {}) => {
      const search = new URLSearchParams()
      if (params.source_id) search.set('source_id', params.source_id)
      if (params.since) search.set('since', params.since)
      if (params.until) search.set('until', params.until)
      return request<DataQualitySummary>(`/data-quality/summary?${search.toString()}`)
    },
    jobsSummary: (params: { source_id?: string; since?: string; until?: string } = {}) => {
      const search = new URLSearchParams()
      if (params.source_id) search.set('source_id', params.source_id)
      if (params.since) search.set('since', params.since)
      if (params.until) search.set('until', params.until)
      return request<JobsSummary>(`/data-quality/jobs-summary?${search.toString()}`)
    },
  },
  correlation: {
    list: (page = 1, pageSize = 20) => request<Page<EventCorrelation>>(`/correlation?page=${page}&page_size=${pageSize}`),
    get: (id: string) => request<EventCorrelation>(`/correlation/${id}`),
    recompute: (payload: { time_window_seconds?: number; spatial_threshold_meters?: number } = {}) =>
      request<RecomputeCorrelationsResult>('/correlation/recompute', { method: 'POST', body: JSON.stringify(payload) }),
    review: (id: string, review_status: 'confirmed' | 'rejected') =>
      request<EventCorrelation>(`/correlation/${id}/review`, { method: 'POST', body: JSON.stringify({ review_status }) }),
  },
  audit: {
    list: (page = 1, pageSize = 20) => request<Page<AuditRecord>>(`/audit?page=${page}&page_size=${pageSize}`),
  },
  users: {
    list: () => request<User[]>('/users'),
  },
  evidence: {
    list: (params: { page?: number; page_size?: number; evidence_type?: string; event_id?: string } = {}) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.evidence_type) search.set('evidence_type', params.evidence_type)
      if (params.event_id) search.set('event_id', params.event_id)
      return request<Page<Evidence>>(`/evidence?${search.toString()}`)
    },
    get: (id: string) => request<Evidence>(`/evidence/${id}`),
    create: (payload: {
      evidence_type: string
      title: string
      summary?: string
      event_id?: string
      raw_record_id?: string
      observation_id?: string
      content?: string
      external_reference_uri?: string
      integrity_hash?: string
    }) => request<Evidence>('/evidence', { method: 'POST', body: JSON.stringify(payload) }),
    update: (id: string, payload: Partial<{ title: string; summary: string; content: string }>) =>
      request<Evidence>(`/evidence/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  },
  relationships: {
    list: (
      params: { page?: number; page_size?: number; relationship_type?: string; origin?: string; review_status?: string; ref_type?: string; ref_id?: string } = {},
    ) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.relationship_type) search.set('relationship_type', params.relationship_type)
      if (params.origin) search.set('origin', params.origin)
      if (params.review_status) search.set('review_status', params.review_status)
      if (params.ref_type) search.set('ref_type', params.ref_type)
      if (params.ref_id) search.set('ref_id', params.ref_id)
      return request<Page<EvidenceRelationship>>(`/relationships?${search.toString()}`)
    },
    get: (id: string) => request<EvidenceRelationship>(`/relationships/${id}`),
    history: (id: string) => request<ReviewHistoryEntry[]>(`/relationships/${id}/history`),
    create: (payload: {
      source_ref_type: string
      source_ref_id: string
      target_ref_type: string
      target_ref_id: string
      relationship_type: string
      explanation: string
      supporting_metadata?: Record<string, unknown>
    }) => request<EvidenceRelationship>('/relationships', { method: 'POST', body: JSON.stringify(payload) }),
    review: (id: string, review_status: 'confirmed' | 'rejected' | 'uncertain', review_note?: string) =>
      request<EvidenceRelationship>(`/relationships/${id}/review`, { method: 'POST', body: JSON.stringify({ review_status, review_note }) }),
    reverse: (id: string, note?: string) =>
      request<EvidenceRelationship>(`/relationships/${id}/reverse`, { method: 'POST', body: JSON.stringify({ note }) }),
  },
  conflicts: {
    list: (params: { page?: number; page_size?: number; review_status?: string; event_id?: string } = {}) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.review_status) search.set('review_status', params.review_status)
      if (params.event_id) search.set('event_id', params.event_id)
      return request<Page<Conflict>>(`/conflicts?${search.toString()}`)
    },
    get: (id: string) => request<Conflict>(`/conflicts/${id}`),
    history: (id: string) => request<ReviewHistoryEntry[]>(`/conflicts/${id}/history`),
    detect: (payload: { correlation_batch_id?: string; spatial_conflict_threshold_meters?: number } = {}) =>
      request<DetectConflictsResult>('/conflicts/detect', { method: 'POST', body: JSON.stringify(payload) }),
    resolve: (id: string, review_status: string, resolution_note?: string) =>
      request<Conflict>(`/conflicts/${id}/resolve`, { method: 'POST', body: JSON.stringify({ review_status, resolution_note }) }),
  },
  assessments: {
    list: (params: { page?: number; page_size?: number; status?: string } = {}) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.status) search.set('status', params.status)
      return request<Page<Assessment>>(`/assessments?${search.toString()}`)
    },
    get: (id: string) => request<Assessment>(`/assessments/${id}`),
    create: (payload: {
      title: string
      question: string
      scope_description?: string
      scope_start?: string
      scope_end?: string
      summary?: string
      assumptions?: string[]
      information_gaps?: string[]
      confidence_level?: string
      confidence_rationale?: string
    }) => request<Assessment>('/assessments', { method: 'POST', body: JSON.stringify(payload) }),
    update: (id: string, payload: Record<string, unknown>) =>
      request<Assessment>(`/assessments/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
    revisions: (id: string) => request<AssessmentRevision[]>(`/assessments/${id}/revisions`),
    linkEvidence: (id: string, payload: { role: string; event_id?: string; evidence_id?: string; note?: string }) =>
      request<AssessmentEvidenceLink>(`/assessments/${id}/evidence`, { method: 'POST', body: JSON.stringify(payload) }),
    listEvidenceLinks: (id: string) => request<AssessmentEvidenceLink[]>(`/assessments/${id}/evidence`),
    supersede: (id: string, reason: string) =>
      request<Assessment>(`/assessments/${id}/supersede`, { method: 'POST', body: JSON.stringify({ reason }) }),
  },
  fusion: {
    run: (payload: { time_window_seconds?: number; spatial_threshold_meters?: number; spatial_conflict_threshold_meters?: number } = {}) =>
      request<FusionJob>('/fusion/run', { method: 'POST', body: JSON.stringify(payload) }),
    jobs: (page = 1, pageSize = 10) => request<Page<FusionJob>>(`/fusion/jobs?page=${page}&page_size=${pageSize}`),
    job: (id: string) => request<FusionJob>(`/fusion/jobs/${id}`),
    graph: (params: {
      seed_type: string
      seed_id: string
      max_depth?: number
      max_nodes?: number
      relationship_type?: string[]
      review_status?: string
      source_id?: string
      since?: string
      until?: string
    }) => {
      const search = new URLSearchParams()
      search.set('seed_type', params.seed_type)
      search.set('seed_id', params.seed_id)
      if (params.max_depth) search.set('max_depth', String(params.max_depth))
      if (params.max_nodes) search.set('max_nodes', String(params.max_nodes))
      if (params.relationship_type) params.relationship_type.forEach((t) => search.append('relationship_type', t))
      if (params.review_status) search.set('review_status', params.review_status)
      if (params.source_id) search.set('source_id', params.source_id)
      if (params.since) search.set('since', params.since)
      if (params.until) search.set('until', params.until)
      return request<GraphResponse>(`/fusion/graph?${search.toString()}`)
    },
  },
  media: {
    list: (page = 1, pageSize = 20, mediaType?: string) => {
      const search = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
      if (mediaType) search.set('media_type', mediaType)
      return request<Page<MediaAsset>>(`/media?${search.toString()}`)
    },
    get: (id: string) => request<MediaAsset>(`/media/${id}`),
    upload: (file: File) => {
      const form = new FormData()
      form.set('file', file)
      return request<MediaAsset>('/media', { method: 'POST', body: form })
    },
    // Bearer-token-protected, like events.exportDownload -- returns an
    // in-memory blob URL for an <img>/<video> src, never a raw <a href>
    // that can't carry the Authorization header.
    contentUrl: async (id: string): Promise<string> => {
      const headers = new Headers()
      if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
      const response = await fetch(`${API_BASE}/media/${id}/content`, { headers })
      if (!response.ok) throw new ApiError(response.status, `Failed to load media content (status ${response.status})`, null)
      const blob = await response.blob()
      return URL.createObjectURL(blob)
    },
  },
  cvModels: {
    list: (page = 1, pageSize = 50) => request<Page<CVModel>>(`/cv/models?page=${page}&page_size=${pageSize}`),
    get: (id: string) => request<CVModel>(`/cv/models/${id}`),
    register: (payload: { name: string; version: string; adapter_key: string; supported_media_types: string[]; status?: string }) =>
      request<CVModel>('/cv/models', { method: 'POST', body: JSON.stringify(payload) }),
  },
  inference: {
    submit: (payload: {
      media_asset_id: string
      model_record_id: string
      job_type: 'image_detection' | 'video_frame_analysis'
      confidence_threshold?: number
      nms_iou_threshold?: number
      frame_sample_interval_seconds?: number
      max_frames?: number
      idempotency_key?: string
    }) => request<InferenceJob>('/inference/jobs', { method: 'POST', body: JSON.stringify(payload) }),
    list: (params: { page?: number; page_size?: number; media_asset_id?: string; status?: string } = {}) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.media_asset_id) search.set('media_asset_id', params.media_asset_id)
      if (params.status) search.set('status', params.status)
      return request<Page<InferenceJob>>(`/inference/jobs?${search.toString()}`)
    },
    get: (id: string) => request<InferenceJob>(`/inference/jobs/${id}`),
    detections: (id: string, page = 1, pageSize = 100) =>
      request<Page<DetectionResult>>(`/inference/jobs/${id}/detections?page=${page}&page_size=${pageSize}`),
    retry: (id: string) => request<InferenceJob>(`/inference/jobs/${id}/retry`, { method: 'POST' }),
  },
  detections: {
    review: (id: string, review_status: 'confirmed' | 'rejected', review_note?: string) =>
      request<DetectionResult>(`/detections/${id}/review`, { method: 'POST', body: JSON.stringify({ review_status, review_note }) }),
    promoteToEvidence: (id: string, title: string, summary?: string) =>
      request<Evidence>(`/detections/${id}/promote-to-evidence`, { method: 'POST', body: JSON.stringify({ title, summary }) }),
  },
  evaluation: {
    run: (payload: { model_record_id: string; sample_count?: number; iou_match_threshold?: number; dataset?: EvaluationDataset }) =>
      request<ModelEvaluationRun>('/evaluation/runs', { method: 'POST', body: JSON.stringify(payload) }),
    list: (modelRecordId?: string, page = 1, pageSize = 20) => {
      const search = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
      if (modelRecordId) search.set('model_record_id', modelRecordId)
      return request<Page<ModelEvaluationRun>>(`/evaluation/runs?${search.toString()}`)
    },
    get: (id: string) => request<ModelEvaluationRun>(`/evaluation/runs/${id}`),
  },
  // --- Object tracking --------------------------------------
  tracking: {
    config: () => request<TrackerConfigDefaults>('/tracking/config'),
    submit: (payload: {
      inference_job_id: string
      tracker_key?: string
      min_iou_threshold?: number
      max_missed_frames?: number
      min_hits_to_confirm?: number
      require_class_match?: boolean
      idempotency_key?: string
    }) => request<TrackingJob>('/tracking/jobs', { method: 'POST', body: JSON.stringify(payload) }),
    list: (params: { page?: number; page_size?: number; media_asset_id?: string; status?: string } = {}) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.media_asset_id) search.set('media_asset_id', params.media_asset_id)
      if (params.status) search.set('status', params.status)
      return request<Page<TrackingJob>>(`/tracking/jobs?${search.toString()}`)
    },
    get: (id: string) => request<TrackingJob>(`/tracking/jobs/${id}`),
    retry: (id: string) => request<TrackingJob>(`/tracking/jobs/${id}/retry`, { method: 'POST' }),
    summary: (id: string) => request<TrackingJobSummary>(`/tracking/jobs/${id}/summary`),
    tracks: (id: string, params: { page?: number; page_size?: number; state?: string } = {}) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 50))
      if (params.state) search.set('state', params.state)
      return request<Page<Track>>(`/tracking/jobs/${id}/tracks?${search.toString()}`)
    },
    frameTracks: (id: string, frameIndex: number) => request<TrackObservation[]>(`/tracking/jobs/${id}/frames/${frameIndex}/tracks`),
  },
  tracks: {
    get: (id: string) => request<Track>(`/tracking/tracks/${id}`),
    observations: (id: string, params: { page?: number; page_size?: number; frame_min?: number; frame_max?: number } = {}) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 100))
      if (params.frame_min !== undefined) search.set('frame_min', String(params.frame_min))
      if (params.frame_max !== undefined) search.set('frame_max', String(params.frame_max))
      return request<Page<TrackObservation>>(`/tracking/tracks/${id}/observations?${search.toString()}`)
    },
    motion: (id: string) => request<TrackMotion>(`/tracking/tracks/${id}/motion`),
    annotations: (id: string) => request<TrackAnnotation[]>(`/tracking/tracks/${id}/annotations`),
    annotate: (id: string, payload: { annotation_type: string; note?: string; supersedes_annotation_id?: string }) =>
      request<TrackAnnotation>(`/tracking/tracks/${id}/annotations`, { method: 'POST', body: JSON.stringify(payload) }),
  },
  trackingEvaluation: {
    run: (payload: { tracker_key?: string; min_iou_threshold?: number; max_missed_frames?: number; min_hits_to_confirm?: number; require_class_match?: boolean } = {}) =>
      request<TrackingEvaluationRun>('/tracking/evaluation/runs', { method: 'POST', body: JSON.stringify(payload) }),
    list: (trackerKey?: string, page = 1, pageSize = 20) => {
      const search = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
      if (trackerKey) search.set('tracker_key', trackerKey)
      return request<Page<TrackingEvaluationRun>>(`/tracking/evaluation/runs?${search.toString()}`)
    },
    get: (id: string) => request<TrackingEvaluationRun>(`/tracking/evaluation/runs/${id}`),
  },
  // --- Geospatial intelligence -------------------------------
  geospatial: {
    overview: (recordTypes?: GeoRecordType[]) => {
      const search = new URLSearchParams()
      recordTypes?.forEach((t) => search.append('record_types', t))
      return request<GeospatialOverview>(`/geospatial/overview?${search.toString()}`)
    },
    viewport: (params: {
      min_lat: number; max_lat: number; min_lon: number; max_lon: number
      record_types?: GeoRecordType[]; since?: string; until?: string; timestamp_type?: string; max_results?: number
    }) => {
      const search = new URLSearchParams()
      search.set('min_lat', String(params.min_lat))
      search.set('max_lat', String(params.max_lat))
      search.set('min_lon', String(params.min_lon))
      search.set('max_lon', String(params.max_lon))
      params.record_types?.forEach((t) => search.append('record_types', t))
      if (params.since) search.set('since', params.since)
      if (params.until) search.set('until', params.until)
      if (params.timestamp_type) search.set('timestamp_type', params.timestamp_type)
      if (params.max_results) search.set('max_results', String(params.max_results))
      return request<GeospatialQueryResult>(`/geospatial/viewport?${search.toString()}`)
    },
    radius: (params: {
      center_latitude: number; center_longitude: number; radius_km: number
      record_types?: GeoRecordType[]; since?: string; until?: string; timestamp_type?: string; max_results?: number
    }) => {
      const search = new URLSearchParams()
      search.set('center_latitude', String(params.center_latitude))
      search.set('center_longitude', String(params.center_longitude))
      search.set('radius_km', String(params.radius_km))
      params.record_types?.forEach((t) => search.append('record_types', t))
      if (params.since) search.set('since', params.since)
      if (params.until) search.set('until', params.until)
      if (params.timestamp_type) search.set('timestamp_type', params.timestamp_type)
      if (params.max_results) search.set('max_results', String(params.max_results))
      return request<GeospatialQueryResult>(`/geospatial/radius?${search.toString()}`)
    },
    qualitySummary: (recordTypes?: GeoRecordType[]) => {
      const search = new URLSearchParams()
      recordTypes?.forEach((t) => search.append('record_types', t))
      return request<LocationQualitySummary>(`/geospatial/quality/summary?${search.toString()}`)
    },
    qualityIssues: (params: { record_types?: GeoRecordType[]; only_issues?: boolean; limit?: number } = {}) => {
      const search = new URLSearchParams()
      params.record_types?.forEach((t) => search.append('record_types', t))
      if (params.only_issues !== undefined) search.set('only_issues', String(params.only_issues))
      if (params.limit) search.set('limit', String(params.limit))
      return request<LocationQualityRecord[]>(`/geospatial/quality/issues?${search.toString()}`)
    },
    generateRelationships: (payload: { since?: string; until?: string; distance_threshold_m?: number; time_window_seconds?: number } = {}) =>
      request<SpatialRelationshipRunResult>('/geospatial/relationships/generate', { method: 'POST', body: JSON.stringify(payload) }),
    listRelationships: (params: { review_status?: string; limit?: number } = {}) => {
      const search = new URLSearchParams()
      if (params.review_status) search.set('review_status', params.review_status)
      if (params.limit) search.set('limit', String(params.limit))
      return request<SpatialRelationshipCandidate[]>(`/geospatial/relationships?${search.toString()}`)
    },
    timeline: (params: {
      since: string; until: string; record_types?: GeoRecordType[]; timestamp_type?: string; max_results?: number; ascending?: boolean
    }) => {
      const search = new URLSearchParams()
      search.set('since', params.since)
      search.set('until', params.until)
      params.record_types?.forEach((t) => search.append('record_types', t))
      if (params.timestamp_type) search.set('timestamp_type', params.timestamp_type)
      if (params.max_results) search.set('max_results', String(params.max_results))
      if (params.ascending !== undefined) search.set('ascending', String(params.ascending))
      return request<GeospatialQueryResult>(`/geospatial/timeline?${search.toString()}`)
    },
    timeBuckets: (params: { since: string; until: string; bucket_seconds: number; record_types?: GeoRecordType[]; timestamp_type?: string }) => {
      const search = new URLSearchParams()
      search.set('since', params.since)
      search.set('until', params.until)
      search.set('bucket_seconds', String(params.bucket_seconds))
      params.record_types?.forEach((t) => search.append('record_types', t))
      if (params.timestamp_type) search.set('timestamp_type', params.timestamp_type)
      return request<TimeBucketCountsResult>(`/geospatial/timeline/buckets?${search.toString()}`)
    },
    temporalGaps: (params: { record_type: GeoRecordType; since: string; until: string; min_gap_seconds: number; timestamp_type?: string }) => {
      const search = new URLSearchParams()
      search.set('record_type', params.record_type)
      search.set('since', params.since)
      search.set('until', params.until)
      search.set('min_gap_seconds', String(params.min_gap_seconds))
      if (params.timestamp_type) search.set('timestamp_type', params.timestamp_type)
      return request<TemporalGapsResult>(`/geospatial/analytics/temporal-gaps?${search.toString()}`)
    },
    spatialGrid: (params: { record_types?: GeoRecordType[]; since?: string; until?: string; grid_resolution_degrees?: number } = {}) => {
      const search = new URLSearchParams()
      params.record_types?.forEach((t) => search.append('record_types', t))
      if (params.since) search.set('since', params.since)
      if (params.until) search.set('until', params.until)
      if (params.grid_resolution_degrees) search.set('grid_resolution_degrees', String(params.grid_resolution_degrees))
      return request<SpatialGridResult>(`/geospatial/analytics/spatial-grid?${search.toString()}`)
    },
    // Export endpoints return the raw file (Content-Disposition:
    // attachment), never a JSON envelope -- these two fetch it as a
    // Blob and hand back the server-suggested filename so the caller
    // can trigger a real browser download, same bearer-token-protected
    // blob pattern as media.contentUrl above (never a raw <a href> that
    // can't carry the Authorization header).
    exportGeojson: (params: {
      record_types: GeoRecordType[]; min_lat?: number; max_lat?: number; min_lon?: number; max_lon?: number
      since?: string; until?: string; max_features?: number
    }) => fetchGeoExport('/geospatial/export/geojson', params),
    exportCsv: (params: {
      record_types: GeoRecordType[]; min_lat?: number; max_lat?: number; min_lon?: number; max_lon?: number
      since?: string; until?: string; max_features?: number
    }) => fetchGeoExport('/geospatial/export/csv', params),
  },
  // --- Edge AI offline-first operation --------------------
  // JWT-authenticated admin surface only (the Edge Operations Center).
  // The device-authenticated submission endpoints
  // (/edge/sync/batch, /edge/sync/health) are a separate protocol used
  // by actual edge devices and are intentionally never called from here.
  devices: {
    list: (
      params: { page?: number; page_size?: number; administrative_status?: DeviceAdministrativeStatus | string; connectivity_state?: DeviceConnectivityState | string; search?: string } = {},
    ) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.administrative_status) search.set('administrative_status', params.administrative_status)
      if (params.connectivity_state) search.set('connectivity_state', params.connectivity_state)
      if (params.search) search.set('search', params.search)
      return request<Page<Device>>(`/devices?${search.toString()}`)
    },
    get: (id: string) => request<Device>(`/devices/${id}`),
    register: (payload: {
      device_identifier: string
      device_name: string
      device_type: string
      deployment_label?: string
      capabilities?: string[]
      inference_backends?: string[]
      model_manifest?: Record<string, unknown>
      metadata_note?: string
    }) => request<DeviceRegistrationResult>('/devices', { method: 'POST', body: JSON.stringify(payload) }),
    activate: (id: string, reason?: string) => request<Device>(`/devices/${id}/activate`, { method: 'POST', body: JSON.stringify({ reason }) }),
    suspend: (id: string, reason?: string) => request<Device>(`/devices/${id}/suspend`, { method: 'POST', body: JSON.stringify({ reason }) }),
    revoke: (id: string, reason?: string) => request<Device>(`/devices/${id}/revoke`, { method: 'POST', body: JSON.stringify({ reason }) }),
    rotateKey: (id: string) => request<DeviceRegistrationResult>(`/devices/${id}/rotate-key`, { method: 'POST' }),
    healthReports: (id: string, page = 1, pageSize = 20) =>
      request<Page<DeviceHealthReport>>(`/devices/${id}/health-reports?page=${page}&page_size=${pageSize}`),
    statusHistory: (id: string) => request<AuditRecord[]>(`/devices/${id}/status-history`),
    // --- ---------------------------------------------
    maintenance: (id: string, reason?: string) => request<Device>(`/devices/${id}/maintenance`, { method: 'POST', body: JSON.stringify({ reason }) }),
    decommission: (id: string, reason?: string) => request<Device>(`/devices/${id}/decommission`, { method: 'POST', body: JSON.stringify({ reason }) }),
    lifecyclePreview: (id: string, targetStatus: string) =>
      request<LifecyclePreview>(`/devices/${id}/lifecycle-preview?target_status=${encodeURIComponent(targetStatus)}`),
    assignSite: (id: string, siteId: string | null) =>
      request<Device>(`/devices/${id}/site`, { method: 'POST', body: JSON.stringify({ site_id: siteId }) }),
    capabilities: (id: string) => request<DeviceCapability[]>(`/devices/${id}/capabilities`),
    getConfig: (id: string) => request<DeviceConfigState>(`/devices/${id}/config`),
    // Returns 409 on a revision conflict (someone else changed the
    // config since the caller read it) -- the caller must catch this
    // and ask the user to reload and retry, never silently overwrite.
    updateConfig: (id: string, new_config: Record<string, unknown>, expected_revision: number) =>
      request<DeviceConfigState>(`/devices/${id}/config`, { method: 'PUT', body: JSON.stringify({ new_config, expected_revision }) }),
    assignBaseline: (id: string, baseline_id: string) =>
      request<DeviceConfigState>(`/devices/${id}/config/baseline`, { method: 'POST', body: JSON.stringify({ baseline_id }) }),
  },
  // --- Explainable AI, evaluation, scoring and review -------
  analytics: {
    evaluations: {
      overview: (params: { page?: number; page_size?: number; model_record_id?: string } = {}) => {
        const search = new URLSearchParams()
        Object.entries(params).forEach(([k, v]) => v !== undefined && v !== '' && search.set(k, String(v)))
        return request<Page<EvaluationOverviewRow>>(`/model-evaluations?${search.toString()}`)
      },
      get: (id: string) => request<ClassificationEvaluation>(`/model-evaluations/${id}`),
      run: (payload: ClassificationEvaluationRequest) =>
        request<ClassificationEvaluation>('/model-evaluations', { method: 'POST', body: JSON.stringify(payload) }),
    },
    outputs: {
      list: (params: { output_type: ModelOutputType; page?: number; page_size?: number; model_record_id?: string }) => {
        const search = new URLSearchParams()
        Object.entries(params).forEach(([k, v]) => v !== undefined && v !== '' && search.set(k, String(v)))
        return request<ModelOutputPage>(`/model-outputs?${search.toString()}`)
      },
      get: (type: ModelOutputType, id: string) => request<ModelOutput>(`/model-outputs/${type}/${id}`),
      explanation: (type: ModelOutputType, id: string, method?: string) =>
        request<Explanation>(`/model-outputs/${type}/${id}/explanation${method ? `?method=${encodeURIComponent(method)}` : ''}`),
    },
    assessments: {
      rules: () => request<ScoringRules>('/assessment-scoring-rules'),
      score: (assessmentId: string, payload: { rule_key?: string; config_overrides?: Record<string, unknown> } = {}) =>
        request<AssessmentScoreSnapshot>(`/assessments/${assessmentId}/score`, { method: 'POST', body: JSON.stringify(payload) }),
      scores: (assessmentId: string) => request<AssessmentScoreSnapshot[]>(`/assessments/${assessmentId}/scores`),
      reviews: (assessmentId: string) => request<ReviewSummary>(`/assessments/${assessmentId}/reviews`),
      submitReview: (
        assessmentId: string,
        payload: { decision: ReviewDecision; notes: string; change_reason?: string | null; information_flags?: string[]; score_snapshot_id?: string | null },
      ) => request<AssessmentReviewRecord>(`/assessments/${assessmentId}/reviews`, { method: 'POST', body: JSON.stringify(payload) }),
    },
  },
  // --- Enterprise edge fleet management ---------------------
  fleetSites: {
    list: () => request<FleetSite[]>('/fleet/sites'),
    get: (id: string) => request<FleetSite>(`/fleet/sites/${id}`),
    summary: (id: string) => request<FleetSiteSummary>(`/fleet/sites/${id}/summary`),
    create: (payload: { name: string; description?: string; latitude?: number; longitude?: number }) =>
      request<FleetSite>('/fleet/sites', { method: 'POST', body: JSON.stringify(payload) }),
  },
  fleetConfig: {
    listBaselines: () => request<DeviceConfigBaseline[]>('/fleet/config-baselines'),
    getBaseline: (id: string) => request<DeviceConfigBaseline>(`/fleet/config-baselines/${id}`),
    createBaseline: (payload: { name: string; expected_config: Record<string, unknown>; description?: string; version?: number }) =>
      request<DeviceConfigBaseline>('/fleet/config-baselines', { method: 'POST', body: JSON.stringify(payload) }),
  },
  fleetCapabilities: {
    summary: () => request<FleetCapabilitySummaryEntry[]>('/fleet/capabilities/summary'),
  },
  infraAlerts: {
    list: (
      params: { page?: number; page_size?: number; status?: InfraAlertStatus | string; severity?: InfraAlertSeverity | string; device_id?: string; alert_type?: string } = {},
    ) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.status) search.set('status', params.status)
      if (params.severity) search.set('severity', params.severity)
      if (params.device_id) search.set('device_id', params.device_id)
      if (params.alert_type) search.set('alert_type', params.alert_type)
      return request<Page<InfrastructureAlert>>(`/fleet/alerts?${search.toString()}`)
    },
    get: (id: string) => request<InfrastructureAlert>(`/fleet/alerts/${id}`),
    acknowledge: (id: string, note?: string) => request<InfrastructureAlert>(`/fleet/alerts/${id}/acknowledge`, { method: 'POST', body: JSON.stringify({ note }) }),
    resolve: (id: string, note?: string) => request<InfrastructureAlert>(`/fleet/alerts/${id}/resolve`, { method: 'POST', body: JSON.stringify({ note }) }),
    reopen: (id: string, note?: string) => request<InfrastructureAlert>(`/fleet/alerts/${id}/reopen`, { method: 'POST', body: JSON.stringify({ note }) }),
    // No background scheduler exists in this build (same as
    // edgeSync.recoverStale) -- device_offline/device_stale alerts are
    // only ever raised by this explicit sweep, since a silent device
    // makes no request of its own for the inline evaluation path to
    // react to. See backend/app/services/fleet_alert_service.py's
    // module docstring.
    evaluateSweep: () => request<{ evaluated_device_count: number; alerts_touched_count: number }>('/fleet/alerts/evaluate-sweep', { method: 'POST' }),
  },
  fleetAnalytics: {
    overview: () => request<FleetOverview>('/fleet/analytics/overview'),
  },
  edgeSync: {
    records: (
      params: { page?: number; page_size?: number; device_id?: string; sync_status?: SyncRecordStatus | string; record_type?: string } = {},
    ) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.device_id) search.set('device_id', params.device_id)
      if (params.sync_status) search.set('sync_status', params.sync_status)
      if (params.record_type) search.set('record_type', params.record_type)
      return request<Page<SyncRecord>>(`/edge/sync/records?${search.toString()}`)
    },
    get: (id: string) => request<SyncRecord>(`/edge/sync/records/${id}`),
    retry: (id: string, reason?: string) => request<SyncRecord>(`/edge/sync/records/${id}/retry`, { method: 'POST', body: JSON.stringify({ reason }) }),
    cancel: (id: string, reason?: string) => request<SyncRecord>(`/edge/sync/records/${id}/cancel`, { method: 'POST', body: JSON.stringify({ reason }) }),
    queueSummary: () => request<SyncQueueSummary>('/edge/sync/queue/summary'),
    recoverStale: () => request<{ recovered_count: number }>('/edge/sync/recover-stale', { method: 'POST' }),
  },
  edgeConflicts: {
    list: (
      params: { page?: number; page_size?: number; resolution_status?: string; device_id?: string; record_type?: string } = {},
    ) => {
      const search = new URLSearchParams()
      search.set('page', String(params.page ?? 1))
      search.set('page_size', String(params.page_size ?? 20))
      if (params.resolution_status) search.set('resolution_status', params.resolution_status)
      if (params.device_id) search.set('device_id', params.device_id)
      if (params.record_type) search.set('record_type', params.record_type)
      return request<Page<SyncConflict>>(`/edge/conflicts?${search.toString()}`)
    },
    get: (id: string) => request<SyncConflict>(`/edge/conflicts/${id}`),
    resolve: (id: string, resolution_strategy: SyncConflictResolutionStrategy, resolution_note?: string) =>
      request<SyncConflict>(`/edge/conflicts/${id}/resolve`, { method: 'POST', body: JSON.stringify({ resolution_strategy, resolution_note }) }),
  },
}

async function fetchGeoExport(
  path: string,
  params: {
    record_types: GeoRecordType[]; min_lat?: number; max_lat?: number; min_lon?: number; max_lon?: number
    since?: string; until?: string; max_features?: number
  },
): Promise<{ blob: Blob; filename: string }> {
  const search = new URLSearchParams()
  params.record_types.forEach((t) => search.append('record_types', t))
  if (params.min_lat !== undefined) search.set('min_lat', String(params.min_lat))
  if (params.max_lat !== undefined) search.set('max_lat', String(params.max_lat))
  if (params.min_lon !== undefined) search.set('min_lon', String(params.min_lon))
  if (params.max_lon !== undefined) search.set('max_lon', String(params.max_lon))
  if (params.since) search.set('since', params.since)
  if (params.until) search.set('until', params.until)
  if (params.max_features) search.set('max_features', String(params.max_features))

  const headers = new Headers()
  if (getAccessToken()) headers.set('Authorization', `Bearer ${getAccessToken()}`)
  const response = await fetch(`${API_BASE}${path}?${search.toString()}`, { headers })
  if (!response.ok) {
    let detail = `Export failed with status ${response.status}`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') detail = body.detail
    } catch {
      // no JSON body -- keep the generic message
    }
    throw new ApiError(response.status, detail, null)
  }
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const match = /filename="([^"]+)"/.exec(disposition)
  const filename = match ? match[1] : 'geospatial_export'
  const blob = await response.blob()
  return { blob, filename }
}
