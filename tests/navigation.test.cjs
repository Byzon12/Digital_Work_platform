// Build both portals first, then run node --test tests/navigation.test.cjs
const {test} = require('node:test')
const assert = require('node:assert/strict')
const http = require('node:http')
const fs = require('node:fs')
const path = require('node:path')
const os = require('node:os')
const exec = require('node:util').promisify(require('node:child_process').execFile)
const chrome = process.env.CHROME_BIN || (process.platform === 'win32'
  ? 'C:/Program Files/Google/Chrome/Application/chrome.exe' : 'google-chrome')

function boot(role, permissions, expected, heading) {
  const admin = role === 'admin'
  const store = admin ? sessionStorage : localStorage
  const token = admin ? 'dwp.admin.access' : 'dwp.access'
  store.setItem(token,'test')
  window.fetch = async url => {
    const p = new URL(url,location.href).pathname
    let data = {results:[],count:0}
    if (p.endsWith('/me/')) {
      await new Promise(resolve => setTimeout(resolve,150))
      data = {id:2,role:'staff',groups:[],permissions,display_name:'Demo',username:'demo',
        email:'test@example.test',account_type:role,preferences:{}}
    }
    if (p.endsWith('/tasking/')) return Response.json({}, {status:404})
    if (p.endsWith('/assignments/') && role==='worker') data={count:1,results:[
      {id:23,worker:2,listing:1,work_mode:'remote',status:'approved',payment_status:'paid',
       payment_mode:'mock',worker_amount_minor:7500,terms_snapshot:{title:'Inventory review'},attendance:[]}
    ]}
    if (p.endsWith('/assignments/visibility/')) data={hidden:[23],hide_completed:false}
    if (p.endsWith('/assignments/23/messages/')) data={results:[{id:1,body:'Field report received',created_at:'2026-01-02T12:00:00Z',mine:false}]}
    if (p.endsWith('/wallet/')) data = []
    if (p.endsWith('/memberships/')) data = {results:[{organization:2,organization_name:'Demo',role:'owner',is_active:true}]}
    return Response.json(data)
  }
  window.addEventListener('load', () => setTimeout(() => {
    const page = location.pathname + location.search
    if (page === expected && document.body.innerText.includes(heading)) {
      if (!sessionStorage.reloaded) {
        sessionStorage.reloaded = '1'
        location.reload()
        return
      }
      document.body.setAttribute('data-result','pass')
    } else document.body.textContent = page + ' ' + document.body.innerText.slice(0,500)
  },1200))
}

for (const [role,route,heading,permissions=[],expected=route] of [
  ['worker','/worker/my-tasks','No tasks in this view.'],
  ['worker','/worker/my-tasks?filter=Hidden%20Tasks','Restore Task'],
  ['worker','/worker/messages?assignment=23','Field report received'],
  ['employer','/employer/submissions?tab=history','Work Review Center'],
  ['worker','/worker/tasking/99','My tasks',[],'/worker/my-tasks'],
  ['worker','/employer/finance','Overview',[],'/worker/overview'],
  ['admin','/admin/workers/active?search=dev','Workers',['workers.view','dashboard.view']],
  ['admin','/admin/employers/all','Workers',['workers.view'],'/admin/workers/all']
]) test(role + ' ' + route + ' -> ' + expected, async t => {
  const dir = role === 'admin' ? 'admin-web/dist/' : 'web/dist/'
  assert.match(fs.readFileSync(dir+'_redirects','utf8'),/\/\*\s+\/index.html\s+200/)
  const server = http.createServer((req,res) => {
    const asset = /^\/assets\/[\w.-]+$/.test(req.url)
    const file = dir + (asset ? req.url.slice(1) : 'index.html')
    if (!fs.existsSync(file)) return res.writeHead(404).end()
    res.setHeader('Content-Type',asset ? file.endsWith('.js')?'text/javascript':'text/css' : 'text/html')
    const args = [role,permissions,expected,heading].map(x=>JSON.stringify(x)).join(',')
    res.end(fs.readFileSync(file,'utf8').replace('<head>',()=>'<head><script>('+boot+')('+args+')</script>'))
  })
  await new Promise(resolve => server.listen(0,'127.0.0.1',resolve))
  const profile = fs.mkdtempSync(path.join(os.tmpdir(),'dwp-route-'))
  t.after(() => {
    server.close()
    fs.rmSync(profile,{recursive:true,force:true,maxRetries:4})
  })
  const {stdout} = await exec(chrome,['--headless','--disable-gpu','--no-first-run','--user-data-dir='+profile,
    '--virtual-time-budget=7000','--dump-dom','http://127.0.0.1:'+server.address().port+route],
    {windowsHide:true,timeout:60000,maxBuffer:2000000})
  assert.ok(stdout.includes('data-result="pass"'),stdout.slice(-650))
})
