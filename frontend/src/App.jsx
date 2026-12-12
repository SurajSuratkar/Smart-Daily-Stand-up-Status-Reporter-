import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";

const today = new Intl.DateTimeFormat("en", { weekday: "long", month: "long", day: "numeric" }).format(new Date());

function App() {
  const [view, setView] = useState("employee");
  const [teams, setTeams] = useState([]);
  const [teamId, setTeamId] = useState("");
  const [health, setHealth] = useState("Connecting");
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [dashboard, setDashboard] = useState(null);
  const [report, setReport] = useState(null);
  const [risks, setRisks] = useState([]);
  const [selectedDate, setSelectedDate] = useState(() => {
    const now = new Date();
    return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  });
  const [employeeFilter, setEmployeeFilter] = useState("all");
  const [form, setForm] = useState({ user_name: "", yesterday: "", today: "", blockers: "" });

  const team = useMemo(() => teams.find((item) => String(item.id) === teamId), [teams, teamId]);
  const updates = dashboard?.updates || [];
  const filteredUpdates = employeeFilter === "all" ? updates : updates.filter((item) => item.user === employeeFilter);
  const noBlockerValues = new Set(["", "none", "no", "nope", "n/a", "na", "no blockers", "nil", "not applicable"]);
  const hasBlocker = (value) => !noBlockerValues.has(String(value || "").trim().toLowerCase());
  const blockers = updates.filter((item) => hasBlocker(item.blockers)).length;

  const loadTeams = useCallback(async () => {
    try {
      const rows = await api.getTeams();
      setTeams(rows);
      setTeamId((current) => current || (rows[0] ? String(rows[0].id) : ""));
      setHealth("Connected");
    } catch (error) {
      setHealth("Offline");
      setNotice({ type: "error", text: error.message });
    }
  }, []);

  useEffect(() => { loadTeams(); }, [loadTeams]);

  const loadDashboard = useCallback(async () => {
    if (!teamId) return;
    setLoading(true);
    setNotice(null);
    try {
      const results = await Promise.all([
        api.getDashboard(teamId, selectedDate),
        api.getReport(teamId, selectedDate),
        api.getRisks(teamId, selectedDate),
      ]);
      setDashboard(results[0]);
      setReport(results[1]);
      setRisks(results[2].risks || []);
    } catch (error) {
      setNotice({ type: "error", text: error.message });
    } finally {
      setLoading(false);
    }
  }, [teamId, selectedDate]);

  useEffect(() => {
    if (view === "manager" && teamId) loadDashboard();
  }, [view, teamId, loadDashboard]);

  function changeForm(event) {
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }));
  }

  async function submit(event) {
    event.preventDefault();
    if (!teamId) return setNotice({ type: "error", text: "No team exists yet. Create a team through the API first." });
    setBusy(true);
    setNotice(null);
    try {
      const result = await api.submitStandup({
        team_id: Number(teamId),
        user_name: form.user_name.trim(),
        yesterday: form.yesterday.trim(),
        today: form.today.trim(),
        blockers: form.blockers.trim() || "None",
      });
      setNotice({
        type: result.slack_notification === "sent" ? "success" : "warning",
        text: result.slack_notification === "sent"
          ? "Your stand-up was saved and the Slack notification was delivered."
          : "Your stand-up was saved, but Slack notification was not delivered. Check SLACK_WEBHOOK_URL and the backend terminal.",
      });
      setForm((current) => ({ ...current, yesterday: "", today: "", blockers: "" }));
    } catch (error) {
      setNotice({ type: "error", text: error.message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-mark">S</div><div><b>standup</b><small>TEAM WORKSPACE</small></div></div>
        <div className="side-label">WORKSPACE</div>
        <button className={"nav-item " + (view === "employee" ? "active" : "")} onClick={() => { setView("employee"); setNotice(null); }}>✎ <span>Employee portal</span></button>
        <button className={"nav-item " + (view === "manager" ? "active" : "")} onClick={() => { setView("manager"); setNotice(null); }}>▦ <span>Manager dashboard</span></button>
        <div className="sidebar-status"><i className={health === "Connected" ? "online" : ""}/>{health}<button onClick={loadTeams} title="Refresh teams">↻</button></div>
      </aside>

      <main className="main-area">
        <header className="topbar"><span>Workspace <b>/</b> {view === "employee" ? "Employee portal" : "Manager dashboard"}</span><span className="today">{today} <i>S</i></span></header>
        <div className="content">
          <div className="page-heading">
            <div><small>{view === "employee" ? "DAILY CHECK-IN" : "TEAM OVERVIEW"}</small><h1>{view === "employee" ? "Make today count." : "Your team at a glance."}</h1><p>{view === "employee" ? "Share what you completed, what comes next, and anything blocking your progress." : "Review today's progress, team summary, blockers, and risk signals."}</p></div>
            {view === "manager" && <button className="secondary-button" onClick={loadDashboard} disabled={loading}>↻ Refresh</button>}
          </div>

          {notice && <div className={"notice " + notice.type}>{notice.text}<button onClick={() => setNotice(null)}>×</button></div>}

          <section className="team-bar">
            <div><small>CURRENT TEAM</small><b>{team?.name || (teams.length ? "Choose a team" : "No team found")}</b></div>
            <label>Team <select value={teamId} onChange={(event) => { setTeamId(event.target.value); setEmployeeFilter("all"); }} disabled={!teams.length}>
              {teams.length === 0 && <option value="">No teams available</option>}
              {teams.map((item) => <option key={item.id} value={item.id}>{item.name} · #{item.id}</option>)}
            </select></label>
          </section>

          {view === "employee" ? (
            <div className="employee-grid">
              <section className="panel">
                <div className="panel-title"><div><small>YOUR DAILY STAND-UP</small><h2>Today's update</h2></div><span className="tag">3 prompts</span></div>
                <form onSubmit={submit}>
                  <label>Your name<input name="user_name" value={form.user_name} onChange={changeForm} placeholder="e.g. Suraj" maxLength="120" required /></label>
                  <label>What did you accomplish yesterday?<textarea name="yesterday" value={form.yesterday} onChange={changeForm} placeholder="Share the key tasks you completed…" rows="4" required /></label>
                  <label>What are you working on today?<textarea name="today" value={form.today} onChange={changeForm} placeholder="Describe your priorities for today…" rows="4" required /></label>
                  <label>Any blockers? <em>Optional</em><textarea name="blockers" value={form.blockers} onChange={changeForm} placeholder="Mention anything slowing you down, or leave blank…" rows="3" /></label>
                  <div className="form-bottom"><span>Your update is shared with your team manager.</span><button className="primary-button" disabled={busy || !teams.length}>{busy ? "Submitting…" : "↗ Submit stand-up"}</button></div>
                </form>
              </section>
              <aside className="coach-card"><div className="coach-icon">✦</div><h3>Small updates. Better teamwork.</h3><p>A useful stand-up is clear, specific, and honest. Focus on outcomes rather than long task lists.</p><div className="tip"><b>Good update tip</b><span>Instead of “worked on API”, try “completed the team endpoint and added validation for duplicate teams.”</span></div><div className="coach-foot">✓ Be transparent about blockers so your team can help.</div></aside>
            </div>
          ) : (
            <div className="manager-grid">
              <section className="history-toolbar panel">
                <label>Report date <input type="date" value={selectedDate} max={new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10)} onChange={(event) => { setSelectedDate(event.target.value); setEmployeeFilter("all"); }} /></label>
                <label>Employee <select value={employeeFilter} onChange={(event) => setEmployeeFilter(event.target.value)}>
                  <option value="all">All employees</option>
                  {[...new Set(updates.map((item) => item.user))].sort().map((name) => <option key={name} value={name}>{name}</option>)}
                </select></label>
                <span className="history-hint">Viewing {selectedDate === dashboard?.date ? "selected day" : "historical report"}</span>
              </section>
              <div className="stats">
                <Stat label="Updates received" value={loading ? "—" : updates.length} note={selectedDate === dashboard?.date ? "Selected day's submissions" : "Historical submissions"}/>
                <Stat label="No blockers" value={loading ? "—" : Math.max(updates.length - blockers, 0)} note="Clear progress"/>
                <Stat label="Reported blockers" value={loading ? "—" : blockers} note="Need attention" alert={blockers > 0}/>
                <Stat label="Risks detected" value={loading ? "—" : risks.length} note="Automated checks" alert={risks.length > 0}/>
              </div>
              <section className="panel">
                <div className="panel-title"><div><small>AI TEAM BRIEFING</small><h2>Daily summary</h2></div><span className="live-tag">● TODAY</span></div>
                <div className="summary">{loading ? "Loading report…" : renderMarkdown(report?.report || dashboard?.summary || "No summary available yet.")}</div>
              </section>
              <section className="panel">
                <div className="panel-title"><div><small>TEAM ACTIVITY</small><h2>Stand-up updates</h2></div><span className="tag">{updates.length} updates</span></div>
                {loading ? <div className="empty">Loading team updates…</div> : filteredUpdates.length === 0 ? <div className="empty"><b>{updates.length ? "No updates for this employee" : "No updates submitted on this date"}</b><span>Try another date or choose all employees.</span></div> : filteredUpdates.map((item, index) => {
                  const blockerReported = hasBlocker(item.blockers);
                  return <article className="update" key={item.user + index}><div className="person">{(item.user || "?").slice(0, 1).toUpperCase()}</div><div className="update-body"><div className="update-head"><b>{item.user}</b><time>{item.created_at ? new Date(item.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "Today"}</time></div><div className="update-columns"><div><small>YESTERDAY</small><p>{item.yesterday}</p></div><div><small>TODAY</small><p>{item.today}</p></div></div><div className={blockerReported ? "blocker has" : "blocker"}>{blockerReported ? "⚠ " + item.blockers : "✓ No blockers reported"}</div></div></article>;
                })}
              </section>
              <section className="panel">
                <div className="panel-title"><div><small>ATTENTION REQUIRED</small><h2>Risk signals</h2></div><span className="tag">{risks.length} detected</span></div>
                {risks.length === 0 ? <div className="risk-clear">✓ <span><b>No major risks detected</b><small>There are no risk signals from the current checks.</small></span></div> : risks.map((risk, index) => <div className="risk-row" key={index}><b>{risk.user} · {risk.type}</b><span>{risk.description}</span></div>)}
              </section>
            </div>
          )}
          <footer>Standup Workspace <span>Clear updates make stronger teams.</span></footer>
        </div>
      </main>
    </div>
  );
}

function renderMarkdown(markdown) {
  const inline = (text) => text.split(/(\*\*[^*]+\*\*)/g).map((part, index) =>
    part.startsWith("**") && part.endsWith("**")
      ? <strong key={index}>{part.slice(2, -2)}</strong>
      : part
  );
  return String(markdown).split("\n").map((line, index) => {
    const trimmed = line.trim();
    if (!trimmed) return <div className="summary-space" key={index} />;
    if (/^[-*]\s+/.test(trimmed)) return <div className="summary-list-item" key={index}>• {inline(trimmed.replace(/^[-*]\s+/, ""))}</div>;
    if (/^#{1,3}\s+/.test(trimmed)) return <h3 className="summary-heading" key={index}>{inline(trimmed.replace(/^#{1,3}\s+/, ""))}</h3>;
    return <p className="summary-line" key={index}>{inline(trimmed)}</p>;
  });
}

function Stat({ label, value, note, alert }) {
  return <div className={"stat " + (alert ? "stat-alert" : "")}><small>{label}</small><strong>{value}</strong><span>{note}</span></div>;
}

export default App;
