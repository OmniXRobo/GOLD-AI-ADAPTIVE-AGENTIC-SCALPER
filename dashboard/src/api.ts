/**
 * Typed client for the GOLD AI ADAPTIVE AGENTIC SCALPER FastAPI backend.
 *
 * Every value the dashboard shows comes through this module. Nothing here
 * invents data: on failure the caller receives an ApiError and must render an
 * explicit error / empty state.
 */

import { nativeApp } from "./native";

// ---------------------------------------------------------------- domains

export type Domain = "historical" | "forward" | "virtual" | "real";
export const DOMAINS: Domain[] = ["historical", "forward", "virtual", "real"];

/** Badge text required for every trade table / metric card. */
export const DOMAIN_BADGE: Record<Domain, string> = {
  historical: "SIMULATED (historical backtest)",
  forward: "SIMULATED (walk-forward OOS)",
  virtual: "SIMULATED (live virtual, estimated fills)",
  real: "ACTUAL BROKER FILLS",
};

export const DOMAIN_TITLE: Record<Domain, string> = {
  historical: "Memory A - Historical backtest",
  forward: "Memory B - Walk-forward (historical out-of-sample)",
  virtual: "Memory C - Live virtual trading",
  real: "Memory D - Real broker executions",
};

// ---------------------------------------------------------------- types

export type Json = string | number | boolean | null | Json[] | { [k: string]: Json };
/** Numeric metric; backend serializes +inf as the string "inf" and NaN as null. */
export type Num = number | "inf" | null;

export interface LoginResponse {
  token: string;
  role: string;
}

export interface Health {
  status?: string;
  [k: string]: unknown;
}

export interface VirtualEngineStatus {
  broker: string;
  symbol: string;
  /** "scalp" or "swing"; each style is its own engine with its own virtual account and memory. */
  style?: string;
  timeframes?: string[];
  ready?: boolean;
  equity?: number;
  open_positions?: number;
  ticks_processed?: number;
  decisions?: number;
  model_version?: string;
  strategy_version?: string;
  learning_started?: string | null;
  last_tick?: string | null;
  fills?: string;
  [k: string]: unknown;
}

export interface MemoryCounts {
  historical: number;
  forward: number;
  virtual: number;
  real: number;
}

export interface Run {
  run_id: string;
  domain: Domain | string;
  kind: string;
  broker: string;
  symbol: string;
  data_source?: string;
  data_hash?: string;
  period_start?: string | null;
  period_end?: string | null;
  strategy_version?: string;
  model_version_start?: string;
  model_version_end?: string;
  params?: Record<string, unknown>;
  metrics?: Metrics;
  created_at?: string;
  [k: string]: unknown;
}

export interface Overview {
  memory_counts: MemoryCounts;
  real_trading_enabled: boolean;
  demo_execution_enabled: boolean;
  emergency_stop: boolean;
  virtual_engines: VirtualEngineStatus[];
  latest_runs: Run[];
  [k: string]: unknown;
}

export interface LiveStatusMessage extends Partial<Overview> {
  type: "status";
}

export interface BrokerStatus {
  broker: string;
  symbol: string;
  connected: boolean;
  account?: string | number | null;
  trade_mode?: string | null;
  spread?: number | null;
  latency_ms?: number | null;
  [k: string]: unknown;
}

export interface FeedStatus {
  live: boolean;
  ok: boolean;
  down_symbols: string[];
  failing_since: string | null;
  last_error: string | null;
  account_mismatch?: string | null;
  links: { broker: string; connected: boolean; reconnects: number; reconnect_failures: number; last_error: string | null }[];
}

export interface LastTick {
  time: string;
  bid: number;
  ask: number;
  spread: number;
}

export interface MarketState {
  broker: string;
  symbol: string;
  ready: boolean;
  regime: string | null;
  features: Record<string, number | null>;
  last_tick: LastTick | null;
  [k: string]: unknown;
}

export interface Instrument {
  broker: string;
  symbol: string;
  instrument: string;
  asset_class: string;
  pip_size: number | null;
  digits: number;
  trades_weekends: boolean;
  sessions_utc: [number, number][];
  max_spread_points: number;
  trade_mode: string;
  ready: boolean;
  regime: string | null;
  last_tick: LastTick | null;
  open_positions: number;
  /** Trade styles running on this instrument. */
  styles?: { style: string; ready: boolean; open_positions: number; timeframes: string[]; max_hold_seconds: number }[];
}

export interface Trade {
  trade_id: string;
  /** Canonical instrument (EURUSD for EURUSD.sd) and its pip size, from the server. */
  instrument?: string;
  pip_size?: number | null;
  run_id?: string | null;
  broker: string;
  account?: string;
  symbol: string;
  side: string;
  lots: number;
  strategy_version?: string;
  model_version?: string;
  entry_time: string;
  entry_price: number;
  exit_time?: string | null;
  exit_price?: number | null;
  exit_reason?: string | null;
  stop_loss?: number;
  take_profit?: number;
  commission?: number;
  swap?: number;
  spread_cost?: number;
  slippage_cost?: number;
  gross_pnl?: number;
  net_pnl: number;
  initial_risk_money?: number;
  r_multiple?: number | null;
  is_estimated_fill?: boolean;
  context?: Record<string, unknown>;
  explanation?: string;
  /** "scalp" or "swing" (older trades are scalping). */
  style?: string;
  [k: string]: unknown;
}

export interface RegimeStat {
  trades: number;
  net: number;
  wins: number;
}

export interface Metrics {
  total_trades: number;
  winning_trades?: number;
  losing_trades?: number;
  win_rate: number;
  net_profit: number;
  gross_profit?: number;
  gross_loss?: number;
  profit_factor: Num;
  max_drawdown: number;
  max_drawdown_pct?: number;
  avg_r_multiple: number;
  expectancy: number;
  sharpe_per_trade?: Num;
  total_commission?: number;
  total_swap?: number;
  total_spread_cost?: number;
  total_slippage_cost?: number;
  monthly: Record<string, number>;
  by_regime: Record<string, RegimeStat>;
  exit_reasons?: Record<string, number>;
  ending_equity?: number;
  /** Optional: only shown when the backend provides them. */
  by_broker?: Record<string, Partial<Metrics> & { trades?: number; net?: number }>;
  calibration?: CalibrationBucket[] | Record<string, unknown>;
  active_positions?: number;
  [k: string]: unknown;
}

export interface CalibrationBucket {
  bucket?: string;
  predicted?: number;
  observed?: number;
  count?: number;
  [k: string]: unknown;
}

export interface TradesResponse {
  domain: Domain;
  label: string;
  simulated: boolean;
  trades: Trade[];
  metrics: Metrics;
  /** The same trades split into exploration (taken to learn) and the model's own approved picks. */
  metrics_by_mode?: { exploration: Metrics; model_approved: Metrics };
}

export interface BacktestRequest {
  source: "db" | "synthetic";
  broker: string;
  symbol: string;
  start?: string;
  end?: string;
  params?: Record<string, unknown>;
}

export interface BacktestResult {
  run_id?: string;
  metrics?: Metrics;
  trades?: Trade[];
  label?: string;
  [k: string]: unknown;
}

export interface WalkForwardRequest extends BacktestRequest {
  train_days?: number;
  validation_days?: number;
  test_days?: number;
  anchored?: boolean;
}

export interface WalkForwardFold {
  fold?: { index?: number; train?: [string, string]; validation?: [string, string]; test?: [string, string] } | number;
  selected?: string | null;
  train_metrics?: Partial<Metrics>;
  validation_metrics?: Partial<Metrics>;
  test_metrics?: Partial<Metrics>;
  candidate_scores?: Record<string, number | null>;
  notes?: string[];
  [k: string]: unknown;
}

export interface WalkForwardReport {
  folds: WalkForwardFold[];
  verdict: string;
  overfit_flags: string[];
  selection_stability: number;
  label: string;
  oos_trades?: number;
  oos_net?: number;
  oos_expectancy?: number;
  run_ids?: string[];
  [k: string]: unknown;
}

export interface ModelInfo {
  version: string;
  strategy_version: string;
  parent?: string | null;
  stage: string;
  created_at: string;
  notes?: string;
  [k: string]: unknown;
}

export interface MaturityGate {
  name: string;
  passed: boolean;
  observed: unknown;
  threshold: unknown;
  [k: string]: unknown;
}

export interface MaturityStages {
  observation_ready: boolean;
  data_sufficient: boolean;
  statistically_validated: boolean;
  operationally_ready: boolean;
  live_authorized: boolean;
}

export interface Maturity {
  score: number | null;
  gates: MaturityGate[];
  stages: MaturityStages;
  uncertainty: Record<string, unknown>;
  required_tests: string[];
  explanation: string;
  [k: string]: unknown;
}

export interface SelfHealing {
  history: Record<string, unknown>[];
  current_diagnosis: Record<string, unknown> | null;
}

/** One engine's latest Trade-History Learner report (agents/trade_learner.py). */
export interface LearnerSummary {
  trades: number;
  expectancy_r: number;
  ci90: [number, number] | null;
  win_rate: number | null;
}

export interface LearnerReport {
  report_id: string;
  created_at: string;
  broker: string;
  symbol: string;
  style: string;
  trades: number;
  trades_with_context: number;
  period: [string, string] | null;
  current_threshold: number;
  all_trades: LearnerSummary;
  chosen_threshold: number | null;
  holdout_current: LearnerSummary | null;
  holdout_chosen: LearnerSummary | null;
  holdout_all: LearnerSummary | null;
  brier: number | null;
  top_features: Record<string, [string, number][]>;
  context_signals: { field: string; rho_earlier: number | null; rho_later: number | null; n_earlier: number; n_later: number; informative: boolean }[];
  registered_version: string | null;
  verdict: string;
  reasons: string[];
  label: string;
}

export interface TradeLearning {
  latest: Record<string, LearnerReport>;
  thresholds: number[];
}

export interface HealthCheck {
  name: string;
  status: string;
  detail?: string | null;
}

export interface SystemHealth {
  overall: string;
  checks: HealthCheck[];
}

/** A virtual (Memory C) or real (Memory D) trade that closed with a positive net result. */
export interface ProfitAlert {
  id: string;
  trade_id: string;
  account: "virtual" | "real";
  account_label: string;
  /** true for virtual trades (estimated fills); false only for actual broker fills */
  simulated: boolean;
  broker: string;
  symbol: string;
  instrument: string;
  digits: number;
  side: "BUY" | "SELL";
  style: string;
  style_label: string;
  lots: number;
  entry_price: number;
  exit_price: number;
  entry_time: string;
  exit_time: string;
  exit_reason: string | null;
  net_pnl: number;
  pips: number | null;
  r_multiple: number;
  exploration: boolean;
}

export interface Signal {
  id: string | number;
  time?: string;
  broker?: string;
  symbol?: string;
  side?: string;
  confidence?: number;
  entry?: number;
  stop_loss?: number;
  take_profit?: number;
  lots?: number;
  explanation?: string;
  status?: string;
  /** One-time action token issued by the backend for this signal. */
  token?: string;
  action_token?: string;
  domain?: string;
  /** Fields as the backend's Signal.to_dict sends them. */
  timestamp?: string;
  expiry?: string;
  suggested_lots?: number;
  risk_reward?: number;
  reason?: string;
  instrument?: string;
  asset_class?: string | null;
  pip_size?: number | null;
  digits?: number;
  sl_pips?: number | null;
  tp_pips?: number | null;
  style?: string;
  style_label?: string;
  max_hold_seconds?: number | null;
  [k: string]: unknown;
}

export interface AgentRow {
  agent: string;
  kind: string;
  style: string;
  version: string;
  model_version: string | null;
  brokers: string[];
  symbols: string[];
  running: boolean;
  champion: boolean;
  trades: number;
  wins: number;
  losses: number;
  win_rate: number | null;
  net_profit: number;
  profit_factor: number | null;
  no_losses?: boolean;
  max_drawdown: number;
  avg_r: number | null;
  first_trade: string | null;
  last_trade: string | null;
}

export interface AgentsBoard {
  domain: "virtual" | "real";
  simulated: boolean;
  agents: AgentRow[];
}

export interface Technical {
  broker: string;
  symbol: string;
  timeframe: string;
  bars: number;
  last_close: number | null;
  last_bar_time: string | null;
  rsi14: number | null;
  macd: { macd: number; signal: number; histogram: number } | null;
  stochastic: { k: number; d: number } | null;
  bollinger: { upper: number; middle: number; lower: number } | null;
  ma50: number | null;
  ma200: number | null;
  pressure: { buy_pct: number; sell_pct: number; bars: number } | null;
  votes: Record<string, number>;
  score: number | null;
  label: string;
  support: number | null;
  resistance: number | null;
  bars_missing: Record<string, number>;
  note: string;
}

export type SignalAction = "approve" | "reject" | "ignore" | "manual";

export interface NewsEvent {
  time: string;
  title: string;
  currency?: string | null;
  forecast?: number | string | null;
  previous?: number | string | null;
  actual?: number | string | null;
  category?: string;
  impact?: string;
  uncertainty?: number | string | null;
  [k: string]: unknown;
}

export interface NewsResponse {
  events: NewsEvent[];
  blackout_active: boolean;
  [k: string]: unknown;
}

export interface Institutional {
  available: boolean;
  features: Record<string, unknown>;
  reason?: string;
}

export interface RiskResponse {
  config: Record<string, unknown>;
  state: Record<string, unknown>;
}

export interface Grant {
  granted_at?: string;
  granted_by?: string;
  expires_at?: string;
  accounts?: string[];
  max_lots?: number;
  [k: string]: unknown;
}

export interface Authorization {
  real_trading_enabled: boolean;
  grant: Grant | null;
  account_allowlist: string[];
  [k: string]: unknown;
}

export interface GrantRequest {
  password: string;
  phrase: string;
  accounts: string[];
  max_lots: number;
  hours: number;
}

export interface AuditEntry {
  time: string;
  actor: string;
  action: string;
  detail: Record<string, unknown>;
}

export interface Backup {
  name?: string;
  path?: string;
  created_at?: string;
  size_bytes?: number;
  [k: string]: unknown;
}

export type Settings = Record<string, unknown>;

// ---------------------------------------------------------------- transport

const TOKEN_KEY = "gold_ai_token";
const ROLE_KEY = "gold_ai_role";

function store(kind: "localStorage" | "sessionStorage"): Storage | null {
  try {
    return window[kind];
  } catch {
    return null;
  }
}

// "Keep me signed in" keeps the token in localStorage, which survives closing the app or browser;
// otherwise it lives in sessionStorage and ends with the tab.
function readKey(key: string): string | null {
  return store("localStorage")?.getItem(key) ?? store("sessionStorage")?.getItem(key) ?? null;
}

export function getToken(): string | null {
  return readKey(TOKEN_KEY);
}
export function getRole(): string | null {
  return readKey(ROLE_KEY);
}
export function isRemembered(): boolean {
  return !!store("localStorage")?.getItem(TOKEN_KEY);
}
export function setSession(token: string, role: string, remember = false, notifyApp = true): void {
  clearSession();
  const s = store(remember ? "localStorage" : "sessionStorage");
  s?.setItem(TOKEN_KEY, token);
  s?.setItem(ROLE_KEY, role);
  if (notifyApp) nativeApp.onSession(token);
}
export function clearSession(): void {
  for (const kind of ["localStorage", "sessionStorage"] as const) {
    store(kind)?.removeItem(TOKEN_KEY);
    store(kind)?.removeItem(ROLE_KEY);
  }
}

export const AUTH_EXPIRED_EVENT = "gold-ai:auth-expired";

export class ApiError extends Error {
  constructor(public status: number, message: string, public path: string) {
    super(message);
    this.name = "ApiError";
  }
}

const GET_TIMEOUT_MS = 30000;

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  // A GET that hangs holds one of the few connections the browser keeps per server, and page scripts queue
  // behind it. Give up after 30 s so a slow server cannot freeze navigation; POSTs (backtests) may run longer.
  const signal = method === "GET" && typeof AbortSignal.timeout === "function" ? AbortSignal.timeout(GET_TIMEOUT_MS) : undefined;
  let res: Response;
  try {
    res = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), signal });
  } catch (e) {
    const err = e as Error;
    if (err.name === "TimeoutError") throw new ApiError(0, `Server did not answer within ${GET_TIMEOUT_MS / 1000} s`, path);
    throw new ApiError(0, `Network error: ${err.message}`, path);
  }
  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!res.ok) {
    if (res.status === 401 && path !== "/api/auth/login") {
      clearSession();
      window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
    }
    const detail =
      data && typeof data === "object" && "detail" in data
        ? JSON.stringify((data as { detail: unknown }).detail)
        : typeof data === "string" && data
          ? data.slice(0, 300)
          : res.statusText;
    throw new ApiError(res.status, `${res.status} ${detail}`, path);
  }
  return data as T;
}

const get = <T,>(p: string) => request<T>("GET", p);
const post = <T,>(p: string, b?: unknown) => request<T>("POST", p, b ?? {});
const enc = encodeURIComponent;

// ---------------------------------------------------------------- endpoints

export interface Investigation {
  target: string;
  status: string;
  reason: string;
  opened_at?: string;
  closed_at?: string;
  closed_by?: string;
  close_reason?: string;
  [k: string]: unknown;
}

export interface AdaptiveStats {
  trades: number;
  expectancy_r: number;
  ci90: [number, number] | null;
  profit_factor: number | null;
  win_rate: number | null;
  max_drawdown_r: number;
  net_pnl: number;
  costs: number;
  avg_win: number | null;
  avg_loss: number | null;
  max_consecutive_losses: number;
  current_losing_streak: number;
}

export interface AdaptiveStrategy extends AdaptiveStats {
  verdict: string;
  reasons: string[];
  symbols: string[];
  styles: string[];
}

export interface AdaptiveSummary {
  headline: string;
  trades: number;
  window_trades: number;
  net_pnl: number;
  expectancy_r: number;
  actions: number;
}

export interface AdaptiveCycle {
  id: string;
  time: string;
  actor: string;
  counting_since: string | null;
  summary: AdaptiveSummary;
  overall: AdaptiveStats;
  window_48h: AdaptiveStats;
  by_strategy: Record<string, AdaptiveStrategy>;
  by_symbol: Record<string, AdaptiveStats>;
  by_style: Record<string, AdaptiveStats>;
  by_session: Record<string, AdaptiveStats>;
  by_regime: Record<string, AdaptiveStats>;
  by_exit: Record<string, AdaptiveStats>;
  failure_patterns: { dimension: string; value: string; trades: number; expectancy_r: number; win_rate: number | null }[];
  challengers: Record<string, unknown>[];
  actions: Record<string, unknown>[];
}

export interface AdaptiveStatus {
  paused: boolean;
  interval_hours: number;
  last_cycle: string | null;
  next_cycle: string;
  cycles_completed: number;
  counting_since: string | null;
  latest: AdaptiveCycle | null;
  history: { id: string; time: string; actor: string; summary: AdaptiveSummary }[];
  champions: Record<string, unknown>;
}

export interface StorageStatus {
  used_pct: number;
  level: string;
  disk_total: number;
  disk_used: number;
  disk_free: number;
  database: { main?: number; wal?: number; shm?: number; free_pages_bytes?: number };
  archive_bytes: number;
  last_cleanup: string | null;
  last_recovered_bytes: number | null;
  suspended_nonessential: boolean;
  auto_cleanup: boolean;
  alerts: { time: string; level: string; used_pct: number }[];
}

export const api = {
  login: (username: string, password: string, remember = false) => post<LoginResponse>("/api/auth/login", { username, password, remember }),
  refreshSession: () => post<LoginResponse>("/api/auth/refresh"),
  health: () => get<Health>("/api/health"),
  overview: () => get<Overview>("/api/overview"),
  brokers: () => get<BrokerStatus[]>("/api/brokers"),
  feed: () => get<FeedStatus>("/api/feed/status"),
  market: (symbol?: string | null) => get<MarketState>(`/api/market/state${symbol ? `?symbol=${enc(symbol)}` : ""}`),
  instruments: () => get<Instrument[]>("/api/instruments"),
  agentsBoard: (domain: "virtual" | "real") => get<AgentsBoard>(`/api/agents/leaderboard?domain=${domain}`),
  trades: (domain: Domain, limit = 200, symbol?: string | null) =>
    get<TradesResponse>(`/api/trades/${domain}?limit=${limit}${symbol ? `&symbol=${enc(symbol)}` : ""}`),
  runs: (domain: "historical" | "forward") => get<Run[]>(`/api/runs?domain=${domain}`),
  backtest: (req: BacktestRequest) => post<BacktestResult>("/api/backtest", req),
  walkforward: (req: WalkForwardRequest) => post<WalkForwardReport>("/api/walkforward", req),
  models: () => get<ModelInfo[]>("/api/models"),
  promote: (version: string) => post<unknown>(`/api/models/${enc(version)}/promote`),
  rollback: (version: string) => post<unknown>(`/api/models/${enc(version)}/rollback`),
  maturity: (broker?: string) => get<Maturity>(`/api/maturity${broker ? `?broker=${enc(broker)}` : ""}`),
  selfHealing: () => get<SelfHealing>("/api/self-healing"),
  tradeLearning: () => get<TradeLearning>("/api/learning/trade-history"),
  systemHealth: () => get<SystemHealth>("/api/system/health"),
  signals: () => get<Signal[]>("/api/signals"),
  profitCloses: (limit = 30) => get<ProfitAlert[]>(`/api/alerts/profit-closes?limit=${limit}`),
  revokeDeviceTokens: () => post<{ ok: boolean }>("/api/auth/device-token/revoke-all", {}),
  signalAction: (id: string | number, action: SignalAction, token: string) =>
    post<unknown>(`/api/signals/${enc(String(id))}/action`, { action, token }),
  news: () => get<NewsResponse>("/api/news"),
  technical: (tf: string, symbol?: string | null) =>
    get<Technical>(`/api/analysis/technical?tf=${enc(tf)}${symbol ? `&symbol=${enc(symbol)}` : ""}`),
  institutional: () => get<Institutional>("/api/institutional"),
  risk: () => get<RiskResponse>("/api/risk"),
  emergencyStop: (active: boolean, reason: string) => post<unknown>("/api/emergency-stop", { active, reason }),
  investigations: () => get<Investigation[]>("/api/strategies/investigations"),
  closeInvestigation: (target: string, reason: string) =>
    post<unknown>("/api/strategies/investigations/close", { target, reason }),
  authorization: () => get<Authorization>("/api/authorization"),
  grant: (req: GrantRequest) => post<unknown>("/api/authorization/grant", req),
  revoke: () => post<unknown>("/api/authorization/revoke"),
  audit: (limit = 200) => get<AuditEntry[]>(`/api/audit?limit=${limit}`),
  backups: () => get<Backup[]>("/api/backups"),
  createBackup: () => post<Backup>("/api/backups"),
  settings: () => get<Settings>("/api/settings"),
  adaptive: () => get<AdaptiveStatus>("/api/adaptive"),
  adaptiveCycle: (id: string) => get<AdaptiveCycle>(`/api/adaptive/cycles/${enc(id)}`),
  adaptiveRun: () => post<{ id: string; summary: AdaptiveSummary }>("/api/adaptive/run"),
  adaptivePause: () => post<{ paused: boolean }>("/api/adaptive/pause"),
  adaptiveResume: () => post<{ paused: boolean }>("/api/adaptive/resume"),
  storage: () => get<StorageStatus>("/api/storage"),
  storageCleanup: () => post<{ reason: string; file_bytes_removed: number; recovered_bytes: number }>("/api/storage/cleanup"),
};

/** Opens /ws/live; reconnects with backoff until the returned closer is called. */
export function connectLive(onMessage: (m: LiveStatusMessage) => void, onState: (connected: boolean) => void): () => void {
  let ws: WebSocket | null = null;
  let closed = false;
  let delay = 1000;
  let timer: number | undefined;
  const open = () => {
    const token = getToken();
    if (!token || closed) return;
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    ws = new WebSocket(`${proto}//${window.location.host}/ws/live?token=${enc(token)}`);
    ws.onopen = () => {
      delay = 1000;
      onState(true);
    };
    ws.onmessage = (ev) => {
      try {
        const m = JSON.parse(String(ev.data));
        if (m && m.type === "status") onMessage(m as LiveStatusMessage);
      } catch {
        /* ignore malformed frames */
      }
    };
    ws.onclose = () => {
      onState(false);
      if (!closed) {
        timer = window.setTimeout(open, delay);
        delay = Math.min(delay * 2, 30000);
      }
    };
    ws.onerror = () => ws?.close();
  };
  open();
  return () => {
    closed = true;
    if (timer) window.clearTimeout(timer);
    ws?.close();
  };
}
