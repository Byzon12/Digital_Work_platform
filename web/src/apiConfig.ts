const configuredApi = import.meta.env.VITE_API_URL?.trim();

export const API = configuredApi || (import.meta.env.DEV
  ? `${window.location.protocol}//${window.location.hostname}:8000/api/v1`
  : `${window.location.origin}/api/v1`);
