// Use the Vite proxy in development so browser requests stay same-origin.
// In production, VITE_API_BASE_URL can point to the separately hosted API.
const API_BASE = (
  import.meta.env.DEV ? "/api" : (import.meta.env.VITE_API_BASE_URL || "/api")
).replace(/\/$/, "");

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(API_BASE + path, {
      ...options,
      headers: {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...options.headers,
      },
    });
  } catch (error) {
    throw new Error(
      `Cannot reach the API at ${API_BASE}. Check that FastAPI is running on http://127.0.0.1:8000 and restart the Vite server. ${error instanceof Error ? error.message : ""}`.trim()
    );
  }

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data.detail || data.message || "Request failed (" + response.status + ")";
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

export const api = {
  getTeams: () => request("/teams"),
  submitStandup: (payload) => request("/standup", { method: "POST", body: JSON.stringify(payload) }),
  getDashboard: (teamId, selectedDate) => request("/dashboard/today/" + encodeURIComponent(teamId) + (selectedDate ? "?selected_date=" + encodeURIComponent(selectedDate) : "")),
  getReport: (teamId, selectedDate) => request("/report/today/" + encodeURIComponent(teamId) + (selectedDate ? "?selected_date=" + encodeURIComponent(selectedDate) : "")),
  getRisks: (teamId, selectedDate) => request("/risk/today/" + encodeURIComponent(teamId) + (selectedDate ? "?selected_date=" + encodeURIComponent(selectedDate) : "")),
};
