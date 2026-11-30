import { useState } from "react";
import { api, type AdaptiveCycle, type AdaptiveStats } from "../api";
import { Card, ConfirmDialog, DataView, Empty, PageHeader, Pill, Stat, Table } from "../components/ui";
import { fmtNum, fmtTime, humanize, useApi } from "../lib";
import { useAuth } from "../state";

const VERDICT_TONE: Record<string, "ok" | "warn" | "bad" | "neutral"> = {
  healthy: "ok",
  insufficient_data: "neutral",
  underperforming: "warn",
  critical: "bad",
};

const r = (x: number | null | undefined) => (x === null || x === undefined ? "n/a" : `${x >= 0 ? "+" : ""}${fmtNum(x, 2)}R`);
const pct = (x: number | null | undefined) => (x === null || x === undefined ? "n/a" : `${fmtNum(x * 100, 1)}%`);

function GroupTable({ groups }: { groups?: Record<string, AdaptiveStats> }) {
  const rows = Object.entries(groups ?? {});
  if (!rows.length) return <Empty>No trades.</Empty>;
  return (
    <Table
      rows={rows}
      rowKey={([k]) => k}
      columns={[
        { key: "k", label: "Group", render: ([k]) => humanize(k) },
        { key: "n", label: "Trades", className: "num", render: ([, s]) => s.trades },
        { key: "w", label: "Win rate", className: "num", render: ([, s]) => pct(s.win_rate) },
        { key: "e", label: "Expectancy", className: "num", render: ([, s]) => r(s.expectancy_r) },
        { key: "pf", label: "PF", className: "num", render: ([, s]) => (s.profit_factor === null ? "n/a" : fmtNum(s.profit_factor, 2)) },
        { key: "net", label: "Net (after costs)", className: "num", render: ([, s]) => fmtNum(s.net_pnl, 2) },
      ]}
    />
  );
}

function CycleView({ c }: { c: AdaptiveCycle }) {
  const strategies = Object.entries(c.by_strategy ?? {});
  return (
    <>
      <Card title="Result of this review" badge={<span className="muted small">{fmtTime(c.time)} · {c.actor}</span>}>
        <p>{c.summary.headline}</p>
        <div className="stats">
          <Stat label="Trades since reset" value={c.overall.trades} />
          <Stat label="Last 48 h" value={c.window_48h.trades} />
          <Stat label="Win rate" value={pct(c.overall.win_rate)} />
          <Stat label="Expectancy" value={r(c.overall.expectancy_r)} hint={c.overall.ci90 ? `90% CI ${r(c.overall.ci90[0])} to ${r(c.overall.ci90[1])}` : undefined} />
          <Stat label="Profit factor" value={c.overall.profit_factor === null ? "n/a" : fmtNum(c.overall.profit_factor, 2)} />
          <Stat label="Max drawdown" value={`${fmtNum(c.overall.max_drawdown_r, 1)}R`} />
          <Stat label="Net after costs" value={fmtNum(c.overall.net_pnl, 2)} hint={`costs ${fmtNum(c.overall.costs, 2)}`} />
          <Stat label="Losing streak" value={c.overall.current_losing_streak} hint={`worst ${c.overall.max_consecutive_losses}`} />
        </div>
      </Card>
      <Card title="Strategies and verdicts">
        <Table
          rows={strategies}
          rowKey={([k]) => k}
          empty="No strategy traded since the reset."
          columns={[
            { key: "v", label: "Strategy version", render: ([k, s]) => <span title={(s.symbols ?? []).join(", ")}>{k}</span> },
            { key: "verdict", label: "Verdict", render: ([, s]) => <Pill tone={VERDICT_TONE[s.verdict] ?? "neutral"}>{humanize(s.verdict)}</Pill> },
            { key: "n", label: "Trades", className: "num", render: ([, s]) => s.trades },
            { key: "e", label: "Expectancy", className: "num", render: ([, s]) => r(s.expectancy_r) },
            { key: "why", label: "Why", render: ([, s]) => (s.reasons ?? []).join("; ") },
          ]}
        />
      </Card>
      <Card title="Actions taken">
        {c.actions?.length ? (
          <ul>
            {c.actions.map((a, i) => (
              <li key={i}>
                <strong>{humanize(String(a.action))}</strong> {String(a.strategy_version ?? "")} {a.reasons ? `: ${(a.reasons as string[]).join("; ")}` : ""}
              </li>
            ))}
          </ul>
        ) : (
          <Empty>No action: evidence did not call for a change.</Empty>
        )}
      </Card>
      <Card title="Recurring failure patterns">
        {c.failure_patterns?.length ? (
          <Table
            rows={c.failure_patterns}
            rowKey={(p) => `${p.dimension}:${p.value}`}
            columns={[
              { key: "d", label: "Where", render: (p) => `${humanize(p.dimension)}: ${p.value}` },
              { key: "n", label: "Trades", className: "num", render: (p) => p.trades },
              { key: "e", label: "Expectancy", className: "num", render: (p) => r(p.expectancy_r) },
              { key: "w", label: "Win rate", className: "num", render: (p) => pct(p.win_rate) },
            ]}
          />
        ) : (
          <Empty>None with at least 10 trades.</Empty>
        )}
      </Card>
      <div className="grid-2">
        <Card title="By instrument"><GroupTable groups={c.by_symbol} /></Card>
        <Card title="By market session (UTC)"><GroupTable groups={c.by_session} /></Card>
        <Card title="By style"><GroupTable groups={c.by_style} /></Card>
        <Card title="By regime at entry"><GroupTable groups={c.by_regime} /></Card>
      </div>
      <Card title="Challengers (research lanes) vs champion">
        <Table
          rows={c.challengers ?? []}
          rowKey={(l, i) => String(l.key ?? i)}
          empty="No research lanes running."
          columns={[
            { key: "k", label: "Lane", render: (l) => String(l.key ?? l.error ?? "") },
            { key: "c", label: "Role", render: (l) => (l.champion ? <Pill tone="ok">champion</Pill> : <Pill>challenger</Pill>) },
            { key: "f", label: "Forward trades", className: "num", render: (l) => String((l.forward as { trades?: number } | undefined)?.trades ?? 0) },
            { key: "e", label: "Expectancy", className: "num", render: (l) => r((l.forward as { expectancy_r?: number } | undefined)?.expectancy_r) },
            { key: "el", label: "Eligible", render: (l) => <Pill tone={l.eligible ? "ok" : "neutral"}>{l.eligible ? "yes" : "no"}</Pill> },
            { key: "why", label: "Why not", render: (l) => ((l.reasons as string[] | undefined) ?? []).join("; ") },
          ]}
        />
      </Card>
    </>
  );
}

export default function AdaptivePage() {
  const st = useApi(api.adaptive, [], 30000);
  const storage = useApi(api.storage, [], 60000);
  const { role } = useAuth();
  const owner = role === "owner" || role === "admin";
  const [selected, setSelected] = useState<string | null>(null);
  const cycle = useApi(() => (selected ? api.adaptiveCycle(selected) : Promise.resolve(null)), [selected]);
  const [confirm, setConfirm] = useState<"run" | "pause" | "resume" | "cleanup" | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  return (
    <>
      <PageHeader
        title="Adaptive AI"
        subtitle="The 48-hour review of virtual results. It changes nothing while evidence is insufficient, locks a strategy at once when a hard limit is breached, and never promotes anything to demo or real trading by itself."
      />
      {msg && <p className="muted">{msg}</p>}
      <DataView state={st}>
        {(s) => (
          <>
            <Card
              title="Review cycle"
              badge={<Pill tone={s.paused ? "warn" : "ok"}>{s.paused ? "paused" : "active"}</Pill>}
              actions={
                owner ? (
                  <div className="row-actions">
                    <button className="btn btn-primary" onClick={() => setConfirm("run")}>Run adaptive review</button>
                    {s.paused ? (
                      <button className="btn" onClick={() => setConfirm("resume")}>Resume</button>
                    ) : (
                      <button className="btn" onClick={() => setConfirm("pause")}>Pause</button>
                    )}
                  </div>
                ) : null
              }
            >
              <div className="stats">
                <Stat label="Last review" value={s.last_cycle ? fmtTime(s.last_cycle) : "never"} />
                <Stat label="Next review" value={s.paused ? "paused" : fmtTime(s.next_cycle)} />
                <Stat label="Reviews completed" value={s.cycles_completed} />
                <Stat label="Counting results since" value={s.counting_since ? fmtTime(s.counting_since) : "all history"} />
              </div>
            </Card>
            {s.latest ? <CycleView c={s.latest} /> : <Empty>No review has run yet. The first runs 30 minutes after the service starts.</Empty>}
            <Card title="Review history">
              <Table
                rows={[...(s.history ?? [])].reverse()}
                rowKey={(h) => h.id}
                empty="No reviews yet."
                columns={[
                  { key: "t", label: "Time", render: (h) => fmtTime(h.time) },
                  { key: "a", label: "By", render: (h) => h.actor },
                  { key: "s", label: "Result", render: (h) => h.summary?.headline },
                  { key: "o", label: "", render: (h) => <button className="btn btn-ghost" onClick={() => setSelected(h.id)}>Open</button> },
                ]}
              />
            </Card>
            {selected && (
              <DataView state={cycle}>{(c) => (c ? <CycleView c={c} /> : <Empty>Not found.</Empty>)}</DataView>
            )}
          </>
        )}
      </DataView>
      <DataView state={storage}>
        {(d) => (
          <Card
            title="VPS storage"
            badge={<Pill tone={d.level === "ok" ? "ok" : d.level === "warning" ? "warn" : "bad"}>{humanize(d.level)}</Pill>}
            actions={owner ? <button className="btn" onClick={() => setConfirm("cleanup")}>Run safe cleanup</button> : null}
          >
            <div className="stats">
              <Stat label="Disk used" value={`${fmtNum(d.used_pct, 1)}%`} hint={`${fmtNum(d.disk_free / 1e9, 1)} GB free`} />
              <Stat label="Database" value={`${fmtNum((d.database?.main ?? 0) / 1e9, 2)} GB`} hint={d.database?.free_pages_bytes !== undefined ? `${fmtNum(d.database.free_pages_bytes / 1e9, 1)} GB reusable inside` : undefined} />
              <Stat label="Tick archive" value={`${fmtNum(d.archive_bytes / 1e9, 2)} GB`} />
              <Stat label="Last cleanup" value={d.last_cleanup ? fmtTime(d.last_cleanup) : "never"} hint={d.last_recovered_bytes !== null && d.last_recovered_bytes !== undefined ? `recovered ${fmtNum(d.last_recovered_bytes / 1e6, 0)} MB` : undefined} />
            </div>
            <p className="muted small">
              Alerts at 70%, safe cleanup at 80%, critical alert at 90%, research paused at 95%. Automatic deletion is {d.auto_cleanup ? "on" : "off (waiting for the owner's approval of the retention policy)"}.
              {d.suspended_nonessential ? " Non-essential research is paused because the disk is almost full." : ""}
            </p>
          </Card>
        )}
      </DataView>
      <ConfirmDialog
        open={confirm !== null}
        title={
          confirm === "run" ? "Run the adaptive review now?" : confirm === "pause" ? "Pause adaptive learning?" : confirm === "resume" ? "Resume adaptive learning?" : "Run the safe storage cleanup?"
        }
        confirmLabel={confirm === "cleanup" ? "Clean up" : confirm === "run" ? "Run review" : humanize(confirm ?? "")}
        body={
          <p>
            {confirm === "cleanup"
              ? "Removes app logs older than the retention period and temp files, and moves old analysis records to compressed archive files. Trades, users and the audit log are never touched."
              : confirm === "run"
                ? "Measures every strategy since the reset. Underperforming ones get a self-healing cycle (candidates are backtested and walk-forward tested, never auto-promoted); a strategy that breached a hard limit is locked."
                : "Audited with your name."}
          </p>
        }
        onConfirm={async () => {
          if (confirm === "run") {
            const res = await api.adaptiveRun();
            setMsg(`Review ${res.id}: ${res.summary.headline}`);
          } else if (confirm === "pause") await api.adaptivePause();
          else if (confirm === "resume") await api.adaptiveResume();
          else if (confirm === "cleanup") {
            const res = await api.storageCleanup();
            setMsg(`Cleanup done: ${fmtNum(res.file_bytes_removed / 1e6, 0)} MB of files removed.`);
            storage.reload();
          }
          st.reload();
        }}
        onClose={() => setConfirm(null)}
      />
    </>
  );
}
