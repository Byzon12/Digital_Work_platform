// node tests/navigation-deployment.mjs <marketplace-origin> <admin-origin>
import assert from 'node:assert/strict'

const [, , marketplace, admin] = process.argv
assert.ok(marketplace && admin, 'Supply both the marketplace and admin origins')
async function shell(origin, route) {
  const url = new URL(route, origin)
  const response = await fetch(url, {redirect:'manual', signal:AbortSignal.timeout(15000)})
  assert.equal(response.status, 200, String(url))
  assert.match(response.headers.get('content-type') ?? '', /text\/html/)
  const html = await response.text()
  const script = html.match(/<script[^>]+src="([^"]+)"/)?.[1]
  assert.ok(script, 'Missing application script at ' + url)
  return new URL(script, url).href
}
for (const [origin, routes] of [
  [marketplace, ['/worker/my-tasks', '/worker/tasking/1', '/employer/submissions?tab=history']],
  [admin, ['/admin/workers/active?search=dev', '/admin/human-resources/payroll']]
]) {
  const root = await shell(origin, '/')
  for (const route of routes) {
    assert.equal(await shell(origin, route), root)
    console.log('SPA fallback passed', origin, route)
  }
}
