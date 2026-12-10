const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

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
  } catch {
    throw new Error("Cannot reach the API. Make sure FastAPI is running and the API URL is correct.");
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
  getDashboard: (teamId) => request("/dashboard/today/" + teamId),
  getReport: (teamId) => request("/report/today/" + teamId),
  getRisks: (teamId) => request("/risk/today/" + teamId),
};