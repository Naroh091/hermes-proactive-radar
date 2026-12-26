// Offline, no Hermes host, DOM or network. Run with Node 18+.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
const read = (name) => readFileSync(new URL('../' + name, import.meta.url), 'utf8')
const desktop = read('desktop/plugin.js')
const bundled = read('dashboard/dist/index.js')
const body = desktop.slice(desktop.indexOf('const BOARD_KEY'), desktop.indexOf('export default')).trimEnd()
assert.ok(bundled.includes(body), 'web dashboard must be regenerated from the desktop source')
new vm.Script(bundled)
let board = { language: 'ko-KR', tasks: [], stats: {} }
const jsx = (type, props) => typeof type === 'function' ? type(props || {}) : { type, ...props }
const ctx = vm.createContext({
  jsx, jsxs: jsx, Fragment: 'fragment', ScrollArea: 'scroll', Button: 'button', Badge: 'badge',
  Skeleton: 'skeleton', SandboxedFrame: 'frame', cn: (...args) => args.filter(Boolean).join(' '),
  useState: init => [typeof init === 'function' ? init() : init, () => {}],
  useRef: val => ({ current: val }), useEffect: () => {}, useMemo: fn => fn(),
  useQuery: () => ({ data: board, isLoading: false, refetch: () => {} })
})
vm.runInContext(body + '\nglobalThis.pack = {TEXT, RadarPage, calendarDate};', ctx, {timeout: 2000})
const {TEXT, RadarPage, calendarDate} = ctx.pack
function keys(obj, prefix = '') {
  return Object.entries(obj).flatMap(([k, v]) => typeof v === 'object'
    ? keys(v, prefix + k + '.') : [prefix + k + ':' + typeof v]).sort()
}
assert.deepEqual(keys(TEXT.ko), keys(TEXT.en))
assert.equal(TEXT.ko.daysLeft(0), '오늘')
assert.equal(TEXT.ko.daysLeft(1), '내일')
assert.equal(TEXT.ko.daysLeft(-2), '2일 전')
assert.equal(TEXT.ko.daysLeft(3), '3일 남음')
assert.equal(calendarDate({month: '1월', day: 3}, 'ko'), '1월 3일')
assert.equal(calendarDate({month: 'Jan', day: 3}, 'en'), '3 Jan')
for (const code of ['ko', 'KO_kr', 'ko-KR', 'en', 'es']) {
  board.language = code
  const lang = code.slice(0,2).toLowerCase()
  const view = RadarPage()
  assert.equal(view.lang, lang)
  assert.ok(JSON.stringify(view).includes(TEXT[lang].empty))
  assert.ok(JSON.stringify(view).includes(TEXT[lang].refresh))
}
board = { language: 'ko', card_kinds: {commitment: {label: {ko:'약속'}, layout:'calendar', icon:'📌'}},
          tasks:[{id:'ex', title:'회의 시간 제안', status:'needs_user', kind:'commitment', proposals:[],
          artifact:{layout:'calendar', due:{month:'1월', day:3, weekday:'일요일'}, days_left:1}}] }
const view = JSON.stringify(RadarPage())
for (const text of ['회의 시간 제안', '내 결정이 필요한 일', '내일']) assert.ok(view.includes(text))
console.log('Desktop and web share ' + keys(TEXT.ko).length + ' Korean labels/functions. Synthetic empty and active boards passed.')
