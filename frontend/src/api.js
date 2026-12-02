// Thin JSON client for the ITETS API. Every write is sent as application/json
// (the server answers 415 otherwise). A 401 anywhere signs the user out of the UI.

let onUnauthorized = () => {};
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

export class ApiError extends Error {
  constructor(status, body) {
    super(body?.message || `Request failed (${status}).`);
    this.status = status;
    this.code = body?.error;
    this.fields = body?.fields || {};
    this.body = body || {};
  }
}

export async function api(path, { method = 'GET', body, query } = {}) {
  let url = path;
  if (query) {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== null && v !== '') params.set(k, v);
    }
    const s = params.toString();
    if (s) url += `?${s}`;
  }
  const opts = { method, credentials: 'same-origin', headers: { Accept: 'application/json' } };
  if (method !== 'GET') {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body ?? {});
  }

  let res;
  try {
    res = await fetch(url, opts);
  } catch {
    throw new ApiError(0, { error: 'network', message: 'Could not reach the server. Check the connection and try again.' });
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    /* empty or non-JSON body */
  }
  if (res.status === 401 && path !== '/api/login') onUnauthorized(data?.error);
  if (!res.ok) throw new ApiError(res.status, data);
  return data;
}
