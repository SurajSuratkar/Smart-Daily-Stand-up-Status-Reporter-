// All protected API calls use the short-lived bearer token returned by /auth/login.
const API_BASE = (import.meta.env.DEV ? "/api" : (import.meta.env.VITE_API_BASE_URL || "/api")).replace(/\/$/, "");
let accessToken = sessionStorage.getItem("standup_access_token") || "";

export function setAccessToken(token) {
  accessToken = token || "";
  if (accessToken) sessionStorage.setItem("standup_access_token", accessToken);
  else sessionStorage.removeItem("standup_access_token");
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(API_BASE + path, {
      ...options,
      headers: {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(accessToken ? { Authorization: "Bearer " + accessToken } : {}),
        ...options.headers,
      },
    });
  } catch (error) {
    throw new Error("Cannot reach the API. Check that FastAPI is running and restart Vite. " + (error instanceof Error ? error.message : ""));
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && path !== "/auth/login") setAccessToken("");
    const detail = data.detail || data.message || "Request failed (" + response.status + ")";
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

export const api = {
  login: (email, password) => request("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  me: () => request("/auth/me"),
  changePassword: (payload) => request("/auth/change-password", { method: "POST", body: JSON.stringify(payload) }),
  getTeams: () => request("/teams"),
  createTeam: (payload) => request("/teams", { method: "POST", body: JSON.stringify(payload) }),
  getEmployees: () => request("/employees"),
  createEmployee: (payload) => request("/employees", { method: "POST", body: JSON.stringify(payload) }),
  assignEmployeeTeam: (email, team_id) => request("/employees/" + encodeURIComponent(email) + "/team", { method: "PATCH", body: JSON.stringify({ team_id }) }),
  submitStandup: (payload) => request("/standup", { method: "POST", body: JSON.stringify(payload) }),
  getDashboard: (teamId, selectedDate) => request("/dashboard/today/" + encodeURIComponent(teamId) + (selectedDate ? "?selected_date=" + encodeURIComponent(selectedDate) : "")),
  getReport: (teamId, selectedDate) => request("/report/today/" + encodeURIComponent(teamId) + (selectedDate ? "?selected_date=" + encodeURIComponent(selectedDate) : "")),
  getRisks: (teamId, selectedDate) => request("/risk/today/" + encodeURIComponent(teamId) + (selectedDate ? "?selected_date=" + encodeURIComponent(selectedDate) : "")),
};
