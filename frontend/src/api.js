async function call(path, method = "GET", body) {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) throw new Error(`${method} ${path} failed: ${response.status}`);
  return response.status === 204 ? null : response.json();
}

export const getConfig = () => call("/config");
export const getEvents = () => call("/events");
export const getCases = () => call("/cases");
export const simulate = () => call("/simulate", "POST");
export const runScenario = (name) => call(`/scenarios/${encodeURIComponent(name)}`, "POST");
export const reset = () => call("/reset", "POST");
export const closeCase = (id, disposition) =>
  call(`/cases/${id}/disposition`, "POST", { disposition });
