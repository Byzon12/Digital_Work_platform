export function handleAdminUnauthorized(response: Response) {
  if (response.status !== 401) return;
  sessionStorage.removeItem('dwp.admin.access');
  window.dispatchEvent(new Event('dwp-admin-session-revoked'));
}
