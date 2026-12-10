// In development, route API calls through Vite's proxy. This avoids
// browser CORS issues between localhost:5173 and 127.0.0.1:8000.
// Set VITE_API_BASE_URL to an absolute API URL only when deploying separately.
const API_BASE = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/$/, "");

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
  getDashboard: (teamId) => request("/dashboard/today/" + encodeURIComponent(teamId)),
  getReport: (teamId) => request("/report/today/" + encodeURIComponent(teamId)),
  getRisks: (teamId) => request("/risk/today/" + encodeURIComponent(teamId)),
};
