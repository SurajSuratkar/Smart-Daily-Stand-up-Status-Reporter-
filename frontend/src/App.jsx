import { useCallback, useEffect, useMemo, useState } from "react";
import { api, setAccessToken } from "./api";

const localDate = () => {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
};

function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);
  const [login, setLogin] = useState({ email: "", password: "" });
  const [view, setView] = useState("workspace");
  const [teams, setTeams] = useState([]);
  const [teamId, setTeamId] = useState("");
  const [employees, setEmployees] = useState([]);
  const [health, setHealth] = useState("Connecting");
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [dashboard, setDashboard] = useState(null);
  const [report, setReport] = useState(null);
  const [risks, setRisks] = useState([]);
  const [selectedDate, setSelectedDate] = useState(localDate);
  const [employeeFilter, setEmployeeFilter] = useState("all");
  const [form, setForm] = useState({ yesterday: "", today: "", blockers: "" });
  const [newEmployee, setNewEmployee] = useState({ name: "", email: "", password: "", team_id: "" });
  const [newTeam, setNewTeam] = useState({ name: "", lead_name: "" });
  const [passwordForm, setPasswordForm] = useState({ current_password: "", new_password: "" });

  const team = useMemo(() => teams.find((item) => String(item.id) === teamId), [teams, teamId]);
  const updates = dashboard?.updates || [];
  const filteredUpdates = employeeFilter === "all" ? updates : updates.filter((item) => item.user === employeeFilter);
  const hasBlocker = (value) => !["", "none", "no", "nope", "n/a", "na", "no blockers", "nil", "not applicable"].includes(String(value || "").trim().toLowerCase());
  const blockers = updates.filter((item) => hasBlocker(item.blockers)).length;

  const loadWorkspace = useCallback(async (profile) => {
    try {
      const rows = await api.getTeams();
      setTeams(rows);
      setTeamId(profile.team_id != null ? String(profile.team_id) : (rows[0] ? String(rows[0].id) : ""));
      if (profile.role === "manager") setEmployees(await api.getEmployees());
      setHealth("Connected");
    } catch (error) {
      setHealth("Offline");
      setNotice({ type: "error", text: error.message });
    }
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const profile = await api.me();
        if (!active) return;
        setUser(profile);
        await loadWorkspace(profile);
      } catch {
        setAccessToken("");
      } finally {
        if (active) setChecking(false);
      }
    })();
    return () => { active = false; };
  }, [loadWorkspace]);

  const loadDashboard = useCallback(async () => {
    if (!teamId || user?.role !== "manager") return;
    setLoading(true);
    setNotice(null);
    try {
      const [dash, summary, riskData] = await Promise.all([
        api.getDashboard(teamId, selectedDate),
        api.getReport(teamId, selectedDate),
        api.getRisks(teamId, selectedDate),
      ]);
      setDashboard(dash);
      setReport(summary);
      setRisks(riskData.risks || []);
    } catch (error) {
      setNotice({ type: "error", text: error.message });
    } finally {
      setLoading(false);
    }
  }, [teamId, selectedDate, user]);

  useEffect(() => {
    if (user?.role === "manager" && view === "workspace") loadDashboard();
  }, [user, view, loadDashboard]);

  async function signIn(event) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      const result = await api.login(login.email, login.password);
      setAccessToken(result.access_token);
      setUser(result.user);
      setView("workspace");
      await loadWorkspace(result.user);
      setLogin({ email: "", password: "" });
    } catch (error) {
      setNotice({ type: "error", text: error.message });
    } finally {
      setBusy(false);
    }
  }

  function signOut() {
    setAccessToken("");
    setUser(null);
    setTeams([]);
    setEmployees([]);
    setDashboard(null);
    setNotice(null);
  }

  async function submitStandup(event) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      const result = await api.submitStandup({
        team_id: Number(teamId),
        user_name: user.name,
        yesterday: form.yesterday.trim(),
        today: form.today.trim(),
        blockers: form.blockers.trim() || "None",
      });
      setNotice({
        type: result.slack_notification === "sent" ? "success" : "warning",
        text: result.slack_notification === "sent" ? "Stand-up saved and Slack notification delivered." : "Stand-up saved, but Slack notification was not delivered.",
      });
      setForm({ yesterday: "", today: "", blockers: "" });
    } catch (error) {
      setNotice({ type: "error", text: error.message });
    } finally {
      setBusy(false);
    }
  }

  async function addEmployee(event) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      await api.createEmployee({ ...newEmployee, team_id: Number(newEmployee.team_id) });
      setNewEmployee({ name: "", email: "", password: "", team_id: "" });
      setEmployees(await api.getEmployees());
      setNotice({ type: "success", text: "Employee account created and assigned to a team." });
    } catch (error) {
      setNotice({ type: "error", text: error.message });
    } finally {
      setBusy(false);
    }
  }

  async function addTeam(event) {
    event.preventDefault();
    setBusy(true);
    try {
      await api.createTeam(newTeam);
      const rows = await api.getTeams();
      setTeams(rows);
      setNewTeam({ name: "", lead_name: "" });
      setNotice({ type: "success", text: "Team created." });
    } catch (error) {
      setNotice({ type: "error", text: error.message });
    } finally {
      setBusy(false);
    }
  }

  async function changePassword(event) {
    event.preventDefault();
    setBusy(true);
    try {
      const result = await api.changePassword(passwordForm);
      setPasswordForm({ current_password: "", new_password: "" });
      setNotice({ type: "success", text: result.message });
      setView("workspace");
    } catch (error) {
      setNotice({ type: "error", text: error.message });
    } finally { setBusy(false); }
  }

  async function changeEmployeeTeam(email, value) {
    try {
      await api.assignEmployeeTeam(email, Number(value));
      setEmployees(await api.getEmployees());
      setNotice({ type: "success", text: "Employee team assignment updated." });
    } catch (error) {
      setNotice({ type: "error", text: error.message });
    }
  }

  if (checking) return <div className="auth-screen"><section className="auth-card"><h1>Standup Workspace</h1><p>Checking your session…</p></section></div>;

  if (!user) return (
    <div className="auth-screen">
      <section className="auth-card">
        <div className="brand-mark">S</div>
        <small>SMART DAILY STAND-UP REPORTER</small>
        <h1>Welcome back.</h1>
        <p>Sign in with the account created by your workspace manager.</p>
        {notice && <div className={"notice " + notice.type}>{notice.text}</div>}
        <form onSubmit={signIn}>
          <label>Email address<input type="email" autoComplete="username" required value={login.email} onChange={(e) => setLogin({ ...login, email: e.target.value })} /></label>
          <label>Password<input type="password" autoComplete="current-password" required value={login.password} onChange={(e) => setLogin({ ...login, password: e.target.value })} /></label>
          <button className="primary-button" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        </form>
        <p className="auth-foot">No public registration. Ask your manager for an account.</p>
      </section>
    </div>
  );

  const isManager = user.role === "manager";
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-mark">S</div><div><b>standup</b><small>TEAM WORKSPACE</small></div></div>
        <div className="side-label">WORKSPACE</div>
        <button className={"nav-item " + (view === "workspace" ? "active" : "")} onClick={() => setView("workspace")}>{isManager ? "▦ Manager dashboard" : "✎ Employee portal"}</button>
        {isManager && <button className={"nav-item " + (view === "people" ? "active" : "")} onClick={() => setView("people")}>♙ People & teams</button>}
        <div className="sidebar-status"><i className={health === "Connected" ? "online" : ""}/>{health}<button onClick={() => loadWorkspace(user)} title="Refresh">↻</button></div>
      </aside>
      <main className="main-area">
        <header className="topbar">
          <span>{user.name} <b>/</b> {isManager ? "Manager" : "Employee"}</span>
          <span className="topbar-actions"><span>{new Date().toLocaleDateString()}</span><button className="secondary-button" onClick={() => { setView("password"); setNotice(null); }}>Change password</button><button className="secondary-button" onClick={signOut}>Sign out</button></span>
        </header>
        <div className="content">
          <div className="page-heading">
            <div><small>{view === "people" ? "WORKSPACE ADMINISTRATION" : isManager ? "TEAM OVERVIEW" : "DAILY CHECK-IN"}</small>
              <h1>{view === "people" ? "People & teams." : isManager ? "Your team at a glance." : "Make today count."}</h1>
              <p>{view === "people" ? "Create employee accounts and manage team assignments." : isManager ? "Review progress, blockers, summaries, and risk signals." : "Share what you completed, what comes next, and anything blocking your progress."}</p>
            </div>
            {isManager && view === "workspace" && <button className="secondary-button" onClick={loadDashboard} disabled={loading}>↻ Refresh</button>}
          </div>
          {notice && <div className={"notice " + notice.type}>{notice.text}<button onClick={() => setNotice(null)}>×</button></div>}
          {view === "password" ? (
            <section className="panel password-panel"><div className="panel-title"><h2>Update your password</h2></div><form onSubmit={changePassword}>
              <label>Current password<input type="password" autoComplete="current-password" required value={passwordForm.current_password} onChange={(e) => setPasswordForm({ ...passwordForm, current_password: e.target.value })} /></label>
              <label>New password <em>At least 12 characters</em><input type="password" minLength="12" autoComplete="new-password" required value={passwordForm.new_password} onChange={(e) => setPasswordForm({ ...passwordForm, new_password: e.target.value })} /></label>
              <button className="primary-button" disabled={busy}>Update password</button>
            </form></section>
          ) : view === "people" && isManager ? (
            <div className="manager-grid">
              <div className="employee-grid">
                <section className="panel"><div className="panel-title"><h2>Create a team</h2></div>
                  <form onSubmit={addTeam}>
                    <label>Team name<input required value={newTeam.name} onChange={(e) => setNewTeam({ ...newTeam, name: e.target.value })} /></label>
                    <label>Team lead name<input value={newTeam.lead_name} onChange={(e) => setNewTeam({ ...newTeam, lead_name: e.target.value })} /></label>
                    <button className="primary-button" disabled={busy}>Create team</button>
                  </form>
                </section>
                <section className="panel"><div className="panel-title"><h2>Create employee account</h2></div>
                  <form onSubmit={addEmployee}>
                    <label>Employee name<input required value={newEmployee.name} onChange={(e) => setNewEmployee({ ...newEmployee, name: e.target.value })} /></label>
                    <label>Employee email<input type="email" required value={newEmployee.email} onChange={(e) => setNewEmployee({ ...newEmployee, email: e.target.value })} /></label>
                    <label>Temporary password <em>At least 12 characters</em><input type="password" minLength="12" required value={newEmployee.password} onChange={(e) => setNewEmployee({ ...newEmployee, password: e.target.value })} /></label>
                    <label>Assign team<select required value={newEmployee.team_id} onChange={(e) => setNewEmployee({ ...newEmployee, team_id: e.target.value })}><option value="">Choose a team</option>{teams.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
                    <button className="primary-button" disabled={busy || !teams.length}>Create employee</button>
                  </form>
                </section>
              </div>
              <section className="panel"><div className="panel-title"><h2>Employee directory</h2><span className="tag">{employees.length} employees</span></div>
                {employees.length === 0 ? <div className="empty">No employee accounts created yet.</div> : employees.map((person) => <div className="employee-row" key={person.email}>
                  <div><b>{person.name}</b><small>{person.email}</small></div>
                  <select value={person.team_id ?? ""} onChange={(e) => changeEmployeeTeam(person.email, e.target.value)}><option value="" disabled>Unassigned</option>{teams.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
                </div>)}
              </section>
            </div>
          ) : isManager ? (
            <div className="manager-grid">
              <section className="team-bar"><div><small>SELECTED TEAM</small><b>{team?.name || "No team selected"}</b></div><label>Team <select value={teamId} onChange={(e) => { setTeamId(e.target.value); setEmployeeFilter("all"); }}><option value="">Choose a team</option>{teams.map((item) => <option key={item.id} value={item.id}>{item.name} · #{item.id}</option>)}</select></label></section>
              <section className="history-toolbar panel">
                <label>Report date<input type="date" value={selectedDate} max={localDate()} onChange={(e) => { setSelectedDate(e.target.value); setEmployeeFilter("all"); }} /></label>
                <label>Employee<select value={employeeFilter} onChange={(e) => setEmployeeFilter(e.target.value)}><option value="all">All employees</option>{[...new Set(updates.map((item) => item.user))].sort().map((name) => <option key={name}>{name}</option>)}</select></label>
              </section>
              <div className="stats">
                <Stat label="Updates received" value={loading ? "—" : updates.length} note="Selected day"/>
                <Stat label="No blockers" value={loading ? "—" : Math.max(updates.length - blockers, 0)} note="Clear progress"/>
                <Stat label="Reported blockers" value={loading ? "—" : blockers} note="Need attention" alert={blockers > 0}/>
                <Stat label="Risks detected" value={loading ? "—" : risks.length} note="Automated checks" alert={risks.length > 0}/>
              </div>
              <section className="panel"><div className="panel-title"><h2>Daily team summary</h2><span className="live-tag">{selectedDate}</span></div><div className="summary">{loading ? "Loading…" : renderMarkdown(report?.report || dashboard?.summary || "No updates yet.")}</div></section>
              <section className="panel"><div className="panel-title"><h2>Stand-up updates</h2><span className="tag">{filteredUpdates.length} updates</span></div>
                {filteredUpdates.length === 0 ? <div className="empty">No updates for this date.</div> : filteredUpdates.map((item, index) => <article className="update" key={item.user + index}><div className="person">{item.user.slice(0, 1).toUpperCase()}</div><div className="update-body"><div className="update-head"><b>{item.user}</b><time>{item.created_at ? new Date(item.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}</time></div><div className="update-columns"><div><small>YESTERDAY</small><p>{item.yesterday}</p></div><div><small>TODAY</small><p>{item.today}</p></div></div><div className={hasBlocker(item.blockers) ? "blocker has" : "blocker"}>{hasBlocker(item.blockers) ? "⚠ " + item.blockers : "✓ No blockers"}</div></div></article>)}
              </section>
              <section className="panel"><div className="panel-title"><h2>Risk signals</h2><span className="tag">{risks.length} detected</span></div>{risks.length === 0 ? <div className="risk-clear">✓ No major risks detected.</div> : risks.map((risk, i) => <div className="risk-row" key={i}><b>{risk.user} · {risk.type}</b><span>{risk.description}</span></div>)}</section>
            </div>
          ) : (
            <div className="employee-grid">
              <section className="panel"><div className="panel-title"><div><small>YOUR DAILY STAND-UP</small><h2>Today's update</h2></div><span className="tag">{team?.name || "No team assigned"}</span></div>
                <form onSubmit={submitStandup}>
                  <label>Employee<input value={user.name} disabled /></label>
                  <label>What did you accomplish yesterday?<textarea required rows="4" value={form.yesterday} onChange={(e) => setForm({ ...form, yesterday: e.target.value })} /></label>
                  <label>What are you working on today?<textarea required rows="4" value={form.today} onChange={(e) => setForm({ ...form, today: e.target.value })} /></label>
                  <label>Any blockers? <em>Optional</em><textarea rows="3" value={form.blockers} onChange={(e) => setForm({ ...form, blockers: e.target.value })} /></label>
                  <div className="form-bottom"><span>Your update is shared with your team manager.</span><button className="primary-button" disabled={busy || !teamId}>{busy ? "Submitting…" : "Submit stand-up"}</button></div>
                </form>
              </section>
              <aside className="coach-card"><div className="coach-icon">✦</div><h3>Small updates. Better teamwork.</h3><p>Be clear, specific, and honest. Mention blockers early so your manager can help.</p></aside>
            </div>
          )}
          <footer>Smart Daily Stand-up Reporter <span>Signed in as {user.email}</span></footer>
        </div>
      </main>
    </div>
  );
}

function renderMarkdown(markdown) {
  return String(markdown).split("\n").map((line, index) => {
    const value = line.trim();
    if (!value) return <div className="summary-space" key={index}/>;
    if (/^[-*]\s+/.test(value)) return <div className="summary-list-item" key={index}>• {value.replace(/^[-*]\s+/, "")}</div>;
    if (/^#{1,3}\s+/.test(value)) return <h3 className="summary-heading" key={index}>{value.replace(/^#{1,3}\s+/, "")}</h3>;
    return <p className="summary-line" key={index}>{value.replace(/\*\*/g, "")}</p>;
  });
}

function Stat({ label, value, note, alert }) {
  return <div className={"stat " + (alert ? "stat-alert" : "")}><small>{label}</small><strong>{value}</strong><span>{note}</span></div>;
}

export default App;
