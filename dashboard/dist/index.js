/* GENERATED from desktop/plugin.js by dashboard/build_web.py — do not edit by hand. */
(function () {
"use strict";
var SDK = window.__HERMES_PLUGIN_SDK__;
if (!SDK) return;
var React = SDK.React;
var _H = SDK.hooks || {};
var useState = _H.useState, useEffect = _H.useEffect, useMemo = _H.useMemo, useRef = _H.useRef;
var _C = SDK.components || {};
var cn = (SDK.utils && SDK.utils.cn) || function () { return Array.prototype.filter.call(arguments, Boolean).join(" "); };
var relativeTime = (SDK.utils && SDK.utils.timeAgo) || function () { return ""; };
var API = "/api/plugins/hermes-proactive-radar";

/* jsx runtime shim (the desktop body is authored against react/jsx-runtime) */
function jsx(type, props, key) { return React.createElement(type, key === undefined ? props : Object.assign({}, props, { key: key })); }
var jsxs = jsx;
var Fragment = React.Fragment;

/* UI primitives: use the host DS where present, else a plain fallback styled by Radar CSS */
var Button = _C.Button || function (p) { var q = Object.assign({ type: "button", className: "rd-ghost" }, p); delete q.variant; delete q.size; return React.createElement("button", q, p.children); };
function ScrollArea(p) { return React.createElement("div", { className: cn("rd-scroll", p.className), style: { overflow: "auto", WebkitOverflowScrolling: "touch" } }, p.children); }
function Skeleton(p) { return React.createElement("div", { className: cn(p.className), style: { background: "var(--rd-panel)", borderRadius: "8px", height: "1.2em" } }); }

/* react-query shim: a single active board query, refetch on interval and on invalidate */
var _activeRefetch = function () {};
function useQuery(opts) {
  var pair = useState({ data: null, loading: true, error: null });
  var st = pair[0], set = pair[1];
  var load = function () {
    return opts.queryFn().then(function (d) { set({ data: d, loading: false, error: null }); })
      .catch(function (e) { set(function (prev) { return { data: prev.data, loading: false, error: e }; }); });
  };
  useEffect(function () {
    _activeRefetch = load; load();
    var id = opts.refetchInterval ? setInterval(load, opts.refetchInterval) : 0;
    return function () { if (id) clearInterval(id); if (_activeRefetch === load) _activeRefetch = function () {}; };
  }, []);
  return { data: st.data, isLoading: st.loading, error: st.error, refetch: load };
}
var queryClient = { invalidateQueries: function () { try { _activeRefetch(); } catch (e) {} } };

/* ctx.rest shim over the web SDK's authenticated fetchJSON */
function _restImpl(path, init) {
  var url = API + path;
  if (!init) return SDK.fetchJSON(url);
  return SDK.fetchJSON(url, { method: init.method || "GET", headers: { "Content-Type": "application/json" }, body: init.body !== undefined ? JSON.stringify(init.body) : undefined });
}

/* ===== shared body (verbatim from desktop/plugin.js) ===== */
const BOARD_KEY = ['radar', 'board']
let rest = null

const TEXT = {
  es: {
    title: 'Radar', tasks: 'en seguimiento', working: 'trabajos activos', youHave: 'te tocan', refresh: 'Actualizar',
    board: 'Tablero', rules: 'Reglas', empty: 'Nada en el radar.', emptyHint: 'Cuando llegue algo que merezca tu atención, aparecerá aquí.',
    error: 'El panel no se pudo cargar: ', proposals: 'Propuestas', proposal: 'propuesta', checklist: 'Pendiente',
    draft: 'Propongo responder', context: 'Correo', later: 'Recordar mañana', mute: 'No avisar más', done: 'Ya está resuelto',
    reportChecklist: 'Lista de pasos', reportSignals: 'Fuentes', reportJobs: 'Trabajo realizado', reportProposals: 'Historial de propuestas', reportError: 'No se pudo cargar la actividad.', waiting: 'en espera', executing: 'en marcha',
    due: 'Vence', jobRunning: 'trabajando', priorityHigh: 'prioridad alta',
    forget: 'Quitar', dismiss: 'Descartar', confirm: 'Confirmar', save: 'Guardar', instruction: 'Qué quieres que cambie…', sender: 'remitente (opcional)',
    effects: { silent: 'no avisar', digest: 'solo resumen', notify: 'avisar siempre', prefer: 'preferir' },
    status: { needs_user: 'Te toca', in_progress: 'En marcha', open: 'Abiertas', waiting: 'Esperando', snoozed: 'Pospuestas' },
    mutedGroup: 'Silenciadas', unmute: 'Reactivar', muted: 'Silenciada: no volverá a avisar.', unmuted: 'Reactivada.',
    patterns: 'Patrones', preferences: 'Reglas de atención', suggestions: 'Te propone una regla', kinds: 'Tipos de tarjeta',
    selected: 'seleccionadas', doneN: 'marcadas como hechas', muteN: 'silenciadas', laterN: 'pospuestas', clearSel: 'Quitar selección',
    send: 'Enviar', sent: 'Anotado, lo retomo', composePlaceholder: 'Escribe para continuar la tarea…',
    stackMore: (n) => `${n} parecidas · ver todas`, stackCollapse: (n) => `Apilar ${n}`,
    noPatterns: 'Aún no hay patrones.', noPrefs: 'Sin reglas guardadas.', daysLeft: (n) => (n === 0 ? 'hoy' : n === 1 ? 'mañana' : n < 0 ? `hace ${-n} días` : `faltan ${n} días`),
    depart: 'Salida', back: 'Vuelta', total: 'Total', order: 'Pedido', vendor: 'Vendedor', delivery: 'Entrega', branch: 'rama', pr: 'PR en borrador',
    draftReady: 'borrador listo', every: 'Horario', question: 'Comprobar', kindsHint: 'Los tipos nuevos salen de tareas repetidas.',
    effect: 'Efecto', scope: 'Ámbito', origin: 'Origen', details: 'Detalle', close: 'Cerrar', stateLabel: 'Estado',
    originMap: { explicit: 'tú la creaste', inferred: 'aprendida', imported: 'importada' },
    taskTab: 'Tareas', rulesTab: 'Reglas de atención', tasksHint: 'Lo que Hermes sigue y lo que necesita de ti.',
    rulesIntro: 'Decide qué merece una alerta, un resumen o más prioridad.',
    rulesNew: 'Nueva regla', rulesEdit: 'Editar regla', rulesSearch: 'Buscar reglas…', rulesAll: 'Todos los elementos',
    rulesConditions: 'Aplicar cuando', rulesAddCondition: 'Añadir condición', rulesRemoveCondition: 'Quitar condición',
    rulesTitle: 'Título de la regla', rulesTitlePlaceholder: 'Ej. Avisarme de respuestas importantes',
    rulesInstruction: 'Instrucciones para Hermes', rulesPromptPlaceholder: 'Describe cuándo se aplica la regla y qué debe hacer Hermes…',
    rulesExpand: 'Ampliar', rulesCollapse: 'Contraer', rulesTitleRequired: 'Escribe un título para la regla.',
    rulesInstructionRequired: 'Escribe las instrucciones para Hermes.', rulesEffect: 'Comportamiento', rulesDimension: 'Actividad',
    rulesCancel: 'Cancelar', rulesDelete: 'Quitar regla', rulesDeleteConfirm: 'Confirmar eliminación',
    rulesSaved: 'Regla guardada.', rulesUpdated: 'Regla actualizada.', rulesDeleted: 'Regla quitada.',
    rulesNoMatch: 'Ninguna regla coincide con la búsqueda.', rulesNone: 'Aún no hay reglas. Crea la primera aquí.',
    rulesConditionError: 'Cada condición necesita un valor y un tipo distinto.', rulesRequired: 'Describe lo que debe cambiar.',
    rulesDuplicate: 'Ya existe una regla con este comportamiento y estas condiciones. Edítala en la lista.',
    rulesGlobalSilence: 'Esto silenciará todos los avisos de esta actividad.',
    rulesView: 'Ver detalles', rulesScopeNames: { account: 'Cuenta', sender: 'Remitente', sender_name: 'Nombre del remitente', message_type: 'Tipo de mensaje', project: 'Proyecto', kind: 'Tipo de tarea', source_kind: 'Origen', repo: 'Repositorio', subject_stem: 'Asunto' },
    rulesDimensionNames: { notification: 'Notificaciones', investigation: 'Investigaciones', response: 'Respuestas' },
    rulesEffectHelp: { silent: 'Sin avisos para lo que coincida', digest: 'Agrupar en un resumen', notify: 'Avisar de cada elemento', prefer: 'Dar más prioridad' },
    focusDetails: 'Más detalles', hideDetails: 'Ocultar detalles', moreActions: 'Más acciones', messageHermes: 'Escribir a Hermes sobre esta tarea…', decisionNeeded: 'Necesita tu decisión',
  },
  en: {
    title: 'Radar', tasks: 'tracked', working: 'jobs running', youHave: 'need you', refresh: 'Refresh',
    board: 'Board', rules: 'Rules', empty: 'Nothing on the radar.', emptyHint: 'When something deserves your attention, it shows up here.',
    error: 'The panel could not load: ', proposals: 'Proposals', proposal: 'proposal', checklist: 'Pending',
    draft: 'Suggested reply', context: 'Email', later: 'Remind me tomorrow', mute: 'Stop notifying', done: 'Already resolved',
    reportChecklist: 'Checklist', reportSignals: 'Sources', reportJobs: 'Work done', reportProposals: 'Proposal history', reportError: 'Activity could not be loaded.', waiting: 'waiting', executing: 'running',
    due: 'Due', jobRunning: 'working', priorityHigh: 'high priority',
    forget: 'Remove', dismiss: 'Dismiss', confirm: 'Confirm', save: 'Save', instruction: 'What should change…', sender: 'sender (optional)',
    effects: { silent: 'never notify', digest: 'digest only', notify: 'always notify', prefer: 'prefer' },
    status: { needs_user: 'Your call', in_progress: 'In progress', open: 'Open', waiting: 'Waiting', snoozed: 'Snoozed' },
    mutedGroup: 'Muted', unmute: 'Unmute', muted: 'Muted: it will not notify again.', unmuted: 'Unmuted.',
    patterns: 'Patterns', preferences: 'Attention rules', suggestions: 'Suggested rule', kinds: 'Card kinds',
    selected: 'selected', doneN: 'marked done', muteN: 'muted', laterN: 'snoozed', clearSel: 'Clear selection',
    send: 'Send', sent: 'Noted, I\'ll pick it up', composePlaceholder: 'Write to continue this task…',
    stackMore: (n) => `${n} similar · show all`, stackCollapse: (n) => `Stack ${n}`,
    noPatterns: 'No patterns yet.', noPrefs: 'No rules saved.', daysLeft: (n) => (n === 0 ? 'today' : n === 1 ? 'tomorrow' : n < 0 ? `${-n} days ago` : `${n} days left`),
    depart: 'Departs', back: 'Returns', total: 'Total', order: 'Order', vendor: 'Vendor', delivery: 'Delivery', branch: 'branch', pr: 'draft PR',
    draftReady: 'draft ready', every: 'Schedule', question: 'Check', kindsHint: 'New kinds come from repeated tasks.',
    effect: 'Effect', scope: 'Scope', origin: 'Origin', details: 'Detail', close: 'Close', stateLabel: 'Status',
    originMap: { explicit: 'you created it', inferred: 'learned', imported: 'imported' },
    taskTab: 'Tasks', rulesTab: 'Attention rules', tasksHint: 'What Hermes is tracking and what needs your input.',
    rulesIntro: 'Choose what deserves an alert, a digest, or higher priority.',
    rulesNew: 'New rule', rulesEdit: 'Edit rule', rulesSearch: 'Search rules…', rulesAll: 'All items',
    rulesConditions: 'Apply when', rulesAddCondition: 'Add condition', rulesRemoveCondition: 'Remove condition',
    rulesTitle: 'Rule title', rulesTitlePlaceholder: 'e.g. Alert me to important replies',
    rulesInstruction: 'Instructions for Hermes', rulesPromptPlaceholder: 'Describe when this rule applies and what Hermes should do…',
    rulesExpand: 'Expand', rulesCollapse: 'Collapse', rulesTitleRequired: 'Give this rule a title.',
    rulesInstructionRequired: 'Write the instructions for Hermes.', rulesEffect: 'Behavior', rulesDimension: 'Activity',
    rulesCancel: 'Cancel', rulesDelete: 'Remove rule', rulesDeleteConfirm: 'Confirm removal',
    rulesSaved: 'Rule saved.', rulesUpdated: 'Rule updated.', rulesDeleted: 'Rule removed.',
    rulesNoMatch: 'No rules match your search.', rulesNone: 'No rules yet. Create the first one here.',
    rulesConditionError: 'Each condition needs a value and a distinct field.', rulesRequired: 'Describe what should change.',
    rulesDuplicate: 'A rule with this behavior and scope already exists. Edit it in the list.',
    rulesGlobalSilence: 'This will mute all alerts for this activity.',
    rulesView: 'View details', rulesScopeNames: { account: 'Account', sender: 'Sender', sender_name: 'Sender name', message_type: 'Message type', project: 'Project', kind: 'Task kind', source_kind: 'Source', repo: 'Repository', subject_stem: 'Subject' },
    rulesDimensionNames: { notification: 'Notifications', investigation: 'Investigations', response: 'Replies' },
    rulesEffectHelp: { silent: 'No alerts for matching items', digest: 'Group into a digest', notify: 'Alert on every matching item', prefer: 'Raise priority' },
    focusDetails: 'More details', hideDetails: 'Hide details', moreActions: 'More actions', messageHermes: 'Message Hermes about this task…', decisionNeeded: 'Needs your decision',
  },
}
const STATUS_ORDER = ['needs_user', 'in_progress', 'open', 'waiting', 'snoozed']
const STYLE = `
.rd-root{
  --rd-desk:var(--background-base,var(--dt-background,#101010));
  --rd-ink:var(--midground-base,var(--dt-foreground,#eeeeee));
  --rd-paper:var(--rd-desk);
  --rd-panel:var(--rd-desk);
  --rd-sub:color-mix(in srgb,var(--rd-ink) 82%,var(--rd-desk));
  --rd-dim:color-mix(in srgb,var(--rd-ink) 64%,var(--rd-desk));
  --rd-faint:color-mix(in srgb,var(--rd-ink) 52%,var(--rd-desk));
  --rd-line:color-mix(in srgb,var(--rd-ink) 17%,transparent);
  --rd-hair:color-mix(in srgb,var(--rd-ink) 10%,transparent);
  --rd-accent:var(--dt-ring,var(--color-ring,var(--rd-ink)));
  --rd-brick:var(--color-destructive,#e66b6b); --rd-amber:var(--color-warning,#ffbd38);
  --rd-ui:var(--theme-font-sans,var(--dt-font-sans,system-ui,sans-serif));
  --rd-mono:var(--theme-font-mono,var(--dt-font-mono,ui-monospace,monospace));
  --rd-radius:var(--theme-radius,8px);
  --rd-sh:0 0 0 transparent; --rd-shb:0 18px 60px rgba(0,0,0,.25);
  position:relative;min-width:0;min-height:100%;display:flex;flex-direction:column;
  color:var(--rd-ink);background:transparent;font-family:var(--rd-ui);
}
.rd-root *{box-sizing:border-box}
.rd-head{display:flex;align-items:center;gap:16px;justify-content:space-between;padding:20px 0;background:transparent;border-bottom:1px solid var(--rd-line)}
.rd-tabs{display:flex;align-items:stretch;gap:0;min-width:0;max-width:100%;overflow-x:auto;border:1px solid var(--rd-line)}
.rd-tab{display:flex;align-items:center;gap:8px;white-space:nowrap;font-family:var(--rd-mono);font-size:.75rem;font-weight:500;letter-spacing:.02em;color:var(--rd-dim);background:transparent;border:0;border-right:1px solid var(--rd-line);padding:8px 12px;min-height:34px;cursor:pointer}
.rd-tab:last-child{border-right:0}
.rd-tab:hover{color:var(--rd-ink);background:color-mix(in srgb,var(--rd-ink) 6%,var(--rd-desk))}
.rd-tab[aria-selected="true"],.rd-tab[aria-selected="true"]:hover{color:var(--rd-desk);background:var(--rd-ink)}
.rd-tab span{font-family:var(--rd-mono);font-size:.65rem;color:inherit;opacity:.8}
.rd-actions{display:flex;gap:7px}
.rd-ghost{font-family:var(--rd-ui);font-weight:600;font-size:.78rem;color:var(--rd-ink);border:1px solid var(--rd-line);background:transparent;padding:7px 12px;border-radius:var(--rd-radius);cursor:pointer}
.rd-ghost:hover{background:var(--rd-paper);border-color:var(--rd-dim)}
.rd-ghost.on{background:var(--rd-ink);color:var(--rd-desk);border-color:var(--rd-ink)}
.rd-root button:focus-visible,.rd-root input:focus-visible,.rd-root select:focus-visible,.rd-root textarea:focus-visible{outline:2px solid var(--rd-accent);outline-offset:2px}

.rd-board{padding:24px 0;width:100%}
.rd-summary{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border:1px solid var(--rd-line);border-radius:var(--rd-radius);background:var(--rd-paper);overflow:hidden}
.rd-summary-item{display:flex;align-items:baseline;gap:10px;padding:14px 18px;border-right:1px solid var(--rd-line)}
.rd-summary-item:last-child{border-right:0}
.rd-summary-item b{font-family:var(--rd-mono);font-size:1.3rem;line-height:1;font-weight:600}
.rd-summary-item span{color:var(--rd-dim);font-size:.76rem}
.rd-page-hint{margin:18px 0 20px;color:var(--rd-dim);font-size:.84rem}
.rd-bento{display:grid;grid-template-columns:minmax(0,1fr);grid-auto-rows:auto;gap:14px;min-width:0;align-content:start;align-items:start}
.rd-secrow{grid-column:1/-1;display:flex;align-items:center;gap:11px;margin-top:2px}
.rd-secrow .l{font-family:var(--rd-ui);font-weight:700;font-size:.66rem;letter-spacing:.2em;text-transform:uppercase;color:var(--rd-dim)}
.rd-secrow .ln{flex:1;height:1px;background:var(--rd-line)}
.rd-secrow .c{font-family:var(--rd-mono);font-size:.7rem;color:var(--rd-faint)}

.rd-bento{position:relative;user-select:none}
.rd-md{grid-column:1}
@media (max-width:620px){.rd-board{padding:16px 0}.rd-summary-item{display:block;padding:12px}.rd-summary-item span{display:block;margin-top:5px}}
.rd-obj[data-checked="true"]{box-shadow:inset 0 0 0 2px var(--rd-accent),var(--rd-sh);background:color-mix(in srgb,var(--rd-accent) 6%,var(--rd-paper))}
.rd-obj.rd-leaving{animation:rd-leave .24s ease forwards;pointer-events:none}
@keyframes rd-leave{to{opacity:0;transform:translateX(26px) scale(.97)}}
.rd-marquee{position:absolute;z-index:4;border:1px solid var(--rd-accent);background:color-mix(in srgb,var(--rd-accent) 13%,transparent);border-radius:4px;pointer-events:none}
.rd-batchbar{position:sticky;left:50%;bottom:16px;transform:translateX(-50%);z-index:6;display:flex;align-items:center;gap:10px;width:max-content;background:var(--rd-ink);color:var(--rd-desk);border-radius:var(--rd-radius);padding:8px 10px 8px 15px;box-shadow:var(--rd-shb);font-size:.85rem;max-width:94%;flex-wrap:wrap}
.rd-batchbar b{font-family:var(--rd-ui);white-space:nowrap}
.rd-batchbar button{font-family:var(--rd-ui);font-weight:600;font-size:.78rem;border-radius:var(--rd-radius);padding:7px 12px;border:0;background:color-mix(in srgb,var(--rd-desk) 14%,var(--rd-ink));color:var(--rd-desk);cursor:pointer;white-space:nowrap}
.rd-batchbar button:hover{background:color-mix(in srgb,var(--rd-desk) 25%,var(--rd-ink))}
.rd-batchbar .x{background:transparent;opacity:.7;padding:7px 8px}

.rd-obj{position:relative;min-width:0;background:var(--rd-paper);border:1px solid var(--rd-line);border-radius:var(--rd-radius);box-shadow:var(--rd-sh);transition:background .15s ease,border-color .15s ease;overflow:hidden;cursor:pointer;text-align:left;width:100%;color:inherit;font:inherit;display:block}
.rd-obj:hover{background:color-mix(in srgb,var(--rd-ink) 8%,var(--rd-desk));border-color:var(--rd-dim)}
.rd-obj[data-sel="true"]{box-shadow:0 0 0 2px var(--rd-ink) inset,var(--rd-sh)}
.rd-task-card{display:flex;align-items:flex-start;gap:14px;padding:18px}
.rd-task-icon{width:20px;height:20px;flex:none;display:grid;place-items:center;color:var(--rd-dim)}
.rd-task-icon svg{width:16px;height:16px}
.rd-task-body{display:flex;flex:1;flex-direction:column;gap:5px;min-width:0}
.rd-task-eyebrow{display:flex;align-items:center;gap:8px;font-size:.65rem;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--rd-dim)}
.rd-task-title{font-size:.96rem;font-weight:650;line-height:1.35}
.rd-task-summary{display:-webkit-box;overflow:hidden;-webkit-box-orient:vertical;-webkit-line-clamp:2;color:var(--rd-sub);font-size:.82rem;line-height:1.45}
.rd-task-facts{display:flex;flex-wrap:wrap;gap:5px 12px;color:var(--rd-dim);font-family:var(--rd-mono);font-size:.69rem;margin-top:5px}
.rd-task-facts span{overflow-wrap:anywhere}
.rd-task-open{flex:none;align-self:center;color:var(--rd-dim);font-size:.72rem;font-weight:600;white-space:nowrap}
.rd-task-card:hover .rd-task-open{color:var(--rd-ink)}
@media (max-width:620px){.rd-task-card{gap:11px;padding:14px}.rd-task-open,.rd-stackmore{display:none}}

/* stacked similar tasks keep the same row shape as individual tasks */
.rd-stackcard{min-height:96px}
.rd-stackn{display:inline-flex;align-items:center;justify-content:center;min-width:22px;height:20px;font-family:var(--rd-mono);font-weight:700;font-size:.68rem;background:var(--rd-ink);color:var(--rd-desk);border-radius:var(--rd-radius);padding:1px 6px}
.rd-stackmore{font-family:var(--rd-ui);font-weight:600;font-size:.72rem;color:var(--rd-dim)}
.rd-collapse{border:1px dashed var(--rd-line);border-radius:var(--rd-radius);background:transparent;color:var(--rd-dim);font-family:var(--rd-ui);font-weight:600;font-size:.8rem;cursor:pointer;min-height:72px;display:flex;align-items:center;justify-content:center;gap:6px}
.rd-collapse:hover{border-color:var(--rd-dim);color:var(--rd-sub)}

/* rail */
.rd-card{background:var(--rd-paper);border:1px solid var(--rd-line);border-radius:var(--rd-radius);padding:14px}
.rd-card h4{font-family:var(--rd-ui);font-weight:700;font-size:.66rem;letter-spacing:.15em;text-transform:uppercase;color:var(--rd-dim);display:flex;justify-content:space-between;align-items:center;margin:0 0 10px}
.rd-rule{display:flex;align-items:center;gap:9px;font-size:.83rem;padding:6px 0;border-top:1px solid var(--rd-hair)}
.rd-rule:first-of-type{border-top:0}
.rd-rule .d{width:7px;height:7px;border-radius:2px;flex:none}
.rd-rule .x{margin-left:auto;color:var(--rd-dim);font-size:.72rem;text-decoration:underline;text-underline-offset:2px;cursor:pointer}
.rd-rulebtn{display:flex;align-items:center;gap:9px;width:100%;background:transparent;border:0;border-top:1px solid var(--rd-hair);cursor:pointer;color:inherit;font:inherit;font-size:.83rem;padding:8px 6px;text-align:left;border-radius:calc(var(--rd-radius) - 2px)}
.rd-rulebtn:first-of-type{border-top:0}
.rd-rulebtn:hover{background:color-mix(in srgb,var(--rd-ink) 8%,var(--rd-desk))}
.rd-rulebtn .d{width:7px;height:7px;border-radius:2px;flex:none}
.rd-rulebtn .nm{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1}
.rd-rulebtn .ef{font-size:.66rem;color:var(--rd-dim);font-family:var(--rd-ui);font-weight:600;flex:none;white-space:nowrap}
.rd-rulebtn .ca{color:var(--rd-faint);flex:none;font-size:.82rem}
.rd-sug{border:1px solid var(--rd-line);background:var(--rd-paper);border-radius:var(--rd-radius);padding:12px 13px}
.rd-sug .k{font-family:var(--rd-ui);font-weight:800;font-size:.6rem;letter-spacing:.13em;text-transform:uppercase;color:var(--rd-dim)}
.rd-sug p{margin:7px 0 10px;font-size:.84rem;line-height:1.44}
.rd-input{font:inherit;font-size:.82rem;border:1px solid var(--rd-line);background:var(--rd-desk);border-radius:var(--rd-radius);padding:8px 10px;color:var(--rd-ink);min-width:0}
.rd-input::placeholder,.rd-compose textarea::placeholder{color:var(--rd-dim)}
.rd-input option{background:var(--rd-paper);color:var(--rd-ink)}
.rd-root .rd-action{font-family:var(--rd-ui);font-size:.78rem;font-weight:600;letter-spacing:normal;line-height:1.2;min-height:32px;padding:7px 11px;border-radius:var(--rd-radius);border:1px solid var(--rd-ink);background:var(--rd-ink);color:var(--rd-desk);box-shadow:none;cursor:pointer}
.rd-root .rd-action[data-rd-variant="outline"],.rd-root .rd-action[data-rd-variant="ghost"]{border-color:var(--rd-line);background:transparent;color:var(--rd-ink)}
.rd-root .rd-action[data-rd-variant="ghost"]{border-color:transparent}
.rd-root .rd-action:hover{filter:brightness(.9)}
.rd-root .rd-action[data-rd-variant="outline"]:hover,.rd-root .rd-action[data-rd-variant="ghost"]:hover{background:var(--rd-panel);filter:none}
.rd-root .rd-action:disabled{opacity:.5;cursor:not-allowed}
.rd-rules-page{padding:24px 0;width:100%}
.rd-rules-layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(340px,410px);gap:24px;align-items:start}
.rd-rules-list{min-width:0}
.rd-rules-lead{display:flex;align-items:center;justify-content:space-between;gap:16px;margin:2px 0 16px}
.rd-rules-lead p{margin:0;max-width:60ch;font-size:.86rem;color:var(--rd-sub);line-height:1.5}
.rd-rules-lead .rd-action{flex:none}
.rd-rule-search{width:100%;margin-bottom:16px}
.rd-rule-row{background:var(--rd-paper);border:1px solid var(--rd-line);border-radius:var(--rd-radius);padding:16px 18px;margin-bottom:10px}
.rd-rule-heading{display:flex;align-items:flex-start;justify-content:space-between;gap:12px}
.rd-rule-identity{min-width:0;display:flex;align-items:center;flex-wrap:wrap;gap:8px 10px;flex:1}
.rd-rule-title{margin:0;font-size:.94rem;font-weight:650;line-height:1.4;overflow-wrap:anywhere}
.rd-rule-prompt{margin:12px 0 0;color:var(--rd-sub);font-size:.84rem;line-height:1.5;white-space:pre-wrap;overflow-wrap:anywhere}
.rd-rule-prompt:not([data-expanded="true"]){display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}
.rd-rule-meta{display:flex;align-items:center;flex-wrap:wrap;gap:6px;color:var(--rd-dim);font-size:.69rem}
.rd-rule-meta span{display:inline-flex;max-width:100%;align-items:center;padding:3px 7px;border:1px solid var(--rd-line);border-radius:var(--rd-radius);overflow-wrap:anywhere}
.rd-rule-meta .rd-rule-effect{color:var(--rd-ink)}
.rd-rule-actions{display:flex;gap:4px;align-items:center;flex:none}
.rd-rule-icon-button{display:grid;place-items:center;width:32px;height:32px;padding:0;border:1px solid var(--rd-line);border-radius:var(--rd-radius);background:transparent;color:var(--rd-sub);cursor:pointer}
.rd-rule-icon-button:hover{background:var(--rd-panel);color:var(--rd-ink)}
.rd-rule-icon-button:focus-visible{outline:2px solid var(--rd-ink);outline-offset:2px}
.rd-rule-icon-button:disabled{opacity:.5;cursor:not-allowed}
.rd-rule-icon-button[data-confirm="true"]{color:var(--rd-brick);border-color:var(--rd-brick)}
.rd-rule-icon-button svg{width:16px;height:16px}
.rd-rules-empty{padding:35px 20px;border:1px dashed var(--rd-line);border-radius:var(--rd-radius);color:var(--rd-dim);font-size:.84rem;text-align:center}
.rd-rule-editor{position:sticky;top:18px;display:flex;flex-direction:column;gap:16px;min-width:0;background:var(--rd-paper);border:1px solid var(--rd-line);border-radius:var(--rd-radius);padding:20px}
.rd-editor-head{display:flex;align-items:center;justify-content:space-between;gap:10px}
.rd-editor-head h2{font-family:var(--font-rules-expanded,var(--rd-ui));font-size:1.04rem;letter-spacing:.03em;font-weight:650;margin:0}
.rd-field{display:flex;flex-direction:column;gap:7px;min-width:0}
.rd-field>span,.rd-effect-field legend,.rd-scope-field legend{font-size:.7rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--rd-dim);margin-bottom:7px}
.rd-field .rd-input{width:100%}
.rd-field textarea.rd-input{resize:vertical;min-height:76px;line-height:1.45}
.rd-root fieldset{border:0;padding:0;margin:0;min-width:0}
.rd-effect-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}
.rd-effect-option{display:flex;align-items:flex-start;gap:7px;min-width:0;border:1px solid var(--rd-line);border-radius:var(--rd-radius);padding:9px;cursor:pointer;background:var(--rd-desk)}
.rd-effect-option[data-selected="true"]{border-color:var(--rd-accent);background:color-mix(in srgb,var(--rd-ink) 8%,var(--rd-desk))}
.rd-effect-option input{accent-color:var(--rd-accent);margin:2px 0 0;flex:none}
.rd-effect-option span{display:block;min-width:0}
.rd-effect-option b{display:block;font-size:.74rem;line-height:1.25}
.rd-effect-option small{display:block;font-size:.66rem;line-height:1.35;color:var(--rd-dim);margin-top:3px}
.rd-scope-field{display:flex;flex-direction:column;gap:8px}
.rd-scope-row{display:grid;grid-template-columns:minmax(110px,135px) minmax(0,1fr) 30px;gap:6px;align-items:center}
.rd-scope-row .rd-input{width:100%}
.rd-scope-remove{width:30px;height:32px;display:grid;place-items:center;border:1px solid var(--rd-line);border-radius:var(--rd-radius);background:transparent;color:var(--rd-sub);font-size:1.1rem;cursor:pointer}
.rd-scope-remove:hover{background:var(--rd-panel)}
.rd-scope-all{margin:0;color:var(--rd-dim);font-size:.77rem}
.rd-scope-field>.rd-action{align-self:flex-start}
.rd-rule-editor>.rd-action:last-child{align-self:flex-start;min-width:110px}
.rd-global-warning{margin:0;padding:9px 11px;border:1px solid color-mix(in srgb,var(--rd-amber) 45%,var(--rd-line));background:color-mix(in srgb,var(--rd-amber) 8%,var(--rd-paper));font-size:.74rem;color:var(--rd-sub)}
.rd-form-error{border-left:2px solid var(--rd-brick);padding:6px 10px;background:color-mix(in srgb,var(--rd-brick) 8%,var(--rd-paper));color:var(--rd-brick);font-size:.78rem}
.rd-rules-supplement{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px;margin-top:24px}
@media (max-width:1050px){.rd-rules-layout{grid-template-columns:1fr}.rd-rule-editor{position:static}}
@media (max-width:620px){.rd-rules-page{padding:16px 0}.rd-rules-lead{align-items:flex-start}.rd-effect-grid{grid-template-columns:1fr 1fr}}
.rd-empty{padding:52px 16px;text-align:center}
.rd-empty .t{font-weight:650;font-size:1rem}
.rd-empty .h{font-size:.84rem;color:var(--rd-dim);margin-top:4px}
.rd-banner{margin:10px 20px -4px;border:1px solid var(--rd-line);border-left:3px solid var(--rd-accent);border-radius:var(--rd-radius);background:var(--rd-paper);padding:9px 12px;font-size:.82rem}
.rd-banner.err{border-left-color:var(--rd-brick);color:var(--rd-brick)}

/* task detail panel */
.rd-scrim{position:fixed;inset:0;z-index:80;background:color-mix(in srgb,var(--rd-desk) 78%,transparent);display:flex;align-items:center;justify-content:center;padding:24px;animation:rd-fade .16s ease}
.rd-focus{display:flex;width:100%;max-width:700px;max-height:88%;animation:rd-pop .2s cubic-bezier(.2,.8,.3,1)}
.rd-focus-panel{flex:1 1 auto;min-width:0;background:var(--rd-paper);border:1px solid var(--rd-line);border-radius:var(--rd-radius);box-shadow:var(--rd-shb);display:flex;flex-direction:column;max-height:88vh;overflow:hidden}
.rd-focus-head{display:flex;align-items:flex-start;justify-content:space-between;gap:10px;padding:15px 16px 11px;border-bottom:1px solid var(--rd-line)}
.rd-focus-eyebrow{font-family:var(--rd-ui);font-weight:700;font-size:.63rem;letter-spacing:.14em;text-transform:uppercase;color:var(--rd-dim)}
.rd-focus-title{font-size:1.1rem;font-weight:700;line-height:1.22;margin-top:3px}
.rd-focus-body{padding:18px 20px;overflow:auto;display:flex;flex-direction:column;gap:16px;min-height:0;flex:1}
.rd-focus-summary{margin:0;color:var(--rd-sub);font-size:.9rem;line-height:1.5}
.rd-focus-section-title{font-family:var(--rd-mono);font-size:.68rem;font-weight:600;letter-spacing:.1em;text-transform:uppercase;color:var(--rd-dim);margin:0 0 9px}
.rd-disclosure{display:inline-flex;align-items:center;gap:7px;align-self:flex-start;padding:4px 0;background:transparent;border:0;color:var(--rd-sub);font:inherit;font-size:.8rem;font-weight:600;cursor:pointer}
.rd-disclosure:hover{color:var(--rd-ink)}
.rd-disclosure .chev{display:inline-block;transition:transform .15s ease}
.rd-disclosure[aria-expanded="true"] .chev{transform:rotate(90deg)}
.rd-focus-extra{display:flex;flex-direction:column;gap:12px;border-top:1px solid var(--rd-line);padding-top:14px}
.rd-artifact{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;border:1px solid var(--rd-line);padding:12px}
.rd-artifact-item{min-width:0;display:flex;flex-direction:column;gap:3px;overflow-wrap:anywhere}
.rd-artifact-item .k{font-family:var(--rd-mono);font-size:.68rem;color:var(--rd-dim);text-transform:uppercase}
.rd-artifact-item .v{font-size:.82rem}
.rd-context,.rd-proposal{border:1px solid var(--rd-line);padding:10px}
.rd-proposal{margin-bottom:8px;font-size:.875rem}
.rd-proposal-detail{margin-top:6px;border:1px solid var(--rd-line);padding:8px;font-size:.75rem;white-space:pre-wrap}
.rd-report{border-top:1px solid var(--rd-line);padding-top:12px;display:flex;flex-direction:column;gap:14px}
.rd-focus-extra>.rd-report:first-child{border-top:0;padding-top:0}
.rd-report h3{font-family:var(--rd-mono);font-size:.7rem;font-weight:600;letter-spacing:.08em;text-transform:uppercase;color:var(--rd-dim);margin:0 0 7px}
.rd-report-item{border:1px solid var(--rd-line);padding:10px 12px;margin-top:6px;font-size:.82rem;line-height:1.45;overflow-wrap:anywhere}
.rd-report-item:first-of-type{margin-top:0}
.rd-report-item b{font-weight:650}
.rd-report-item p{color:var(--rd-sub);margin:5px 0 0;white-space:pre-wrap}
.rd-report-meta{font-family:var(--rd-mono);font-size:.68rem;color:var(--rd-dim);margin-top:3px}
.rd-report-empty{color:var(--rd-dim);font-size:.82rem}
.rd-focus-footer{border-top:1px solid var(--rd-line);padding:14px 20px;display:flex;flex-direction:column;gap:14px}
.rd-task-actions{display:flex;align-items:center;flex-wrap:wrap;gap:7px}
.rd-more-actions{padding-left:8px;border-left:1px solid var(--rd-line)}
.rd-compose{border-top:1px solid var(--rd-line);padding-top:14px;display:flex;flex-direction:column;gap:8px}
.rd-compose-trigger{width:100%;min-height:38px;padding:9px 11px;border:1px solid var(--rd-line);background:transparent;color:var(--rd-dim);font:inherit;font-size:.84rem;text-align:left;cursor:text}
.rd-compose-trigger:hover{border-color:var(--rd-dim);color:var(--rd-sub)}
.rd-compose textarea{font:inherit;font-size:.86rem;border:1px solid var(--rd-line);border-radius:var(--rd-radius);padding:9px 11px;resize:vertical;min-height:72px;background:var(--rd-desk);color:var(--rd-ink)}
.rd-compose .row{display:flex;justify-content:flex-end;align-items:center;gap:8px}
/* info modal — a rule or a pattern opened for its full detail */
.rd-info{width:100%;max-width:430px;max-height:84%;background:var(--rd-paper);border:1px solid var(--rd-line);border-radius:var(--rd-radius);box-shadow:var(--rd-shb);display:flex;flex-direction:column;overflow:hidden;animation:rd-pop .2s cubic-bezier(.2,.8,.3,1)}
.rd-info-head{display:flex;align-items:flex-start;justify-content:space-between;gap:10px;padding:15px 16px 12px;border-bottom:1px solid var(--rd-line)}
.rd-info-eyebrow{display:flex;align-items:center;gap:7px;font-family:var(--rd-ui);font-weight:700;font-size:.63rem;letter-spacing:.14em;text-transform:uppercase;color:var(--rd-dim)}
.rd-info-title{font-size:1.06rem;font-weight:700;line-height:1.25;margin-top:4px;word-break:break-word}
.rd-info-body{padding:6px 16px 14px;overflow:auto;min-height:0}
.rd-info-row{display:grid;grid-template-columns:84px 1fr;gap:10px;padding:9px 0;border-top:1px solid var(--rd-hair);font-size:.85rem;line-height:1.45}
.rd-info-row:first-child{border-top:0}
.rd-info-row .k{font-family:var(--rd-ui);font-weight:600;font-size:.64rem;letter-spacing:.1em;text-transform:uppercase;color:var(--rd-dim);padding-top:2px}
.rd-info-row .v{min-width:0;color:var(--rd-sub);word-break:break-word}
.rd-info-foot{display:flex;flex-wrap:wrap;gap:7px;justify-content:flex-end;padding:11px 14px;border-top:1px solid var(--rd-line);background:var(--rd-panel)}
@keyframes rd-fade{from{opacity:0}to{opacity:1}}
@keyframes rd-pop{from{opacity:0;transform:scale(.97) translateY(6px)}to{opacity:1;transform:none}}
@media (max-width:760px){.rd-focus{flex-direction:column;overflow:auto}.rd-focus-panel{max-height:none}}
@media (max-width:520px){.rd-head{padding:16px 0;gap:8px}.rd-tab{padding:8px}.rd-scrim{padding:10px}.rd-focus{gap:10px}.rd-focus-panel{max-height:calc(100dvh - 20px)}.rd-batchbar{left:0;transform:none}}
@media (prefers-reduced-motion:reduce){.rd-obj,.rd-scrim,.rd-focus{transition:none;animation:none}}
`

function ago(value) {
  const ms = value ? Date.parse(value) : NaN
  if (!Number.isFinite(ms) || typeof relativeTime !== 'function') return ''
  try { return relativeTime(ms) } catch (_err) { return '' }
}
function useBoard() { return useQuery({ queryKey: BOARD_KEY, queryFn: () => rest('/board'), refetchInterval: 30000, staleTime: 5000 }) }
function invalidate() { queryClient.invalidateQueries({ queryKey: BOARD_KEY }) }
async function post(path, body) { const result = await rest(path, { method: 'POST', body }); invalidate(); return result }
async function put(path, body) { const result = await rest(path, { method: 'PUT', body }); invalidate(); return result }
function RadarButton(props) {
  return jsx(Button, { ...props, type: 'button', className: cn('rd-action', props.className), 'data-rd-variant': props.variant || 'default' })
}

function kindOf(board, task) {
  const kinds = (board && board.card_kinds) || {}
  return kinds[task.card_kind] || kinds[task.kind] || kinds.other || { label: {}, icon: '•', hue: 0, layout: 'note' }
}
function label(kind, language) { return (kind.label && (kind.label[language] || kind.label.es || kind.label.en)) || '' }
function layoutOf(task, kind) { return (task.artifact && task.artifact.layout) || kind.layout || 'note' }

/* priority: urgency of open decisions + whether it is the owner's call + due proximity + work in flight */
function scoreOf(task) {
  const ps = task.proposals || []
  const urg = ps.reduce((m, p) => Math.max(m, p.urgency === 'high' ? 3 : p.urgency === 'normal' ? 2 : p.urgency ? 1 : 0), 0)
  const decision = ps.some((p) => p.action_class === 'external' || p.operation === 'ask' || p.operation === 'check')
  const due = task.due_at ? Date.parse(task.due_at) : NaN
  const soon = Number.isFinite(due) && due - Date.now() < 3 * 864e5
  let s = urg
  if (task.status === 'needs_user') s += 2
  if (decision) s += 1
  if (soon) s += 1
  if (task.draft) s += 1
  if (task.jobs_running) s += 1
  return s
}
const TASK_ICON_PATHS = {
  'boarding-pass': ['M3 16l18-9-7 13-3-6-5-1z'],
  receipt: ['M6 3h12v18l-3-2-3 2-3-2-3 2z', 'M9 8h6', 'M9 12h6'],
  ticket: ['M4 6h16v4a2 2 0 0 0 0 4v4H4v-4a2 2 0 0 0 0-4z', 'M12 6v12'],
  calendar: ['M4 5h16v15H4z', 'M8 3v4', 'M16 3v4', 'M4 10h16'],
  tag: ['M3 4h9l9 9-8 8-10-10z', 'M7 8h.01'],
  dial: ['M12 3a9 9 0 1 0 9 9', 'M12 12l5-5'],
  note: ['M6 3h9l3 3v15H6z', 'M9 11h6', 'M9 15h6'],
}
function TaskIcon({ task, kind }) {
  return jsx('svg', { viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.7, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': 'true', children:
    (TASK_ICON_PATHS[layoutOf(task, kind)] || TASK_ICON_PATHS.note).map((d, i) => jsx('path', { d }, i)) })
}

function Card({ task, kind, t, language, selected, checked, leaving, onSelect, onToggle }) {
  const pending = (task.proposals || []).filter((p) => p.status === 'pending' || p.status === 'sent').length
  const sender = task.context && task.context.sender
  const onClick = (e) => { if (e.metaKey || e.ctrlKey || e.shiftKey) { e.preventDefault(); onToggle(task.id) } else onSelect(task.id) }
  return jsxs('button', { type: 'button', className: cn('rd-obj', 'rd-task-card', leaving && 'rd-leaving'), 'data-id': task.id,
    'data-sel': selected ? 'true' : 'false', 'data-checked': checked ? 'true' : 'false', onClick,
    children: [
      jsx('span', { className: 'rd-task-icon', children: jsx(TaskIcon, { task, kind }) }),
      jsxs('span', { className: 'rd-task-body', children: [
        jsx('span', { className: 'rd-task-eyebrow', children: label(kind, language) || task.kind || t.taskTab }),
        jsx('span', { className: 'rd-task-title', children: task.title }),
        task.summary ? jsx('span', { className: 'rd-task-summary', children: task.summary }) : null,
        sender || task.due_at || pending || task.jobs_running ? jsxs('span', { className: 'rd-task-facts', children: [
          sender ? jsx('span', { children: sender }) : null,
          task.due_at ? jsx('span', { children: `${t.due} ${String(task.due_at).slice(0, 10)}` }) : null,
          pending ? jsx('span', { children: `${pending} ${pending === 1 ? t.proposal : t.proposals.toLowerCase()}` }) : null,
          task.jobs_running ? jsx('span', { children: t.jobRunning }) : null,
        ] }) : null,
      ] }),
      jsx('span', { className: 'rd-task-open', children: `${t.rulesView} ›` }),
    ] })
}

function stackKey(task) { return (task.entities && task.entities.repo) || task.card_kind || task.kind || '' }
function makeUnits(items) {  // group similar tasks; a group of 3+ becomes one collapsible stack
  const by = {}
  items.forEach((it) => { const k = stackKey(it); (by[k] = by[k] || []).push(it) })
  const units = []
  Object.keys(by).forEach((k) => {
    const arr = by[k].slice().sort((a, b) => scoreOf(b) - scoreOf(a))
    if (k && arr.length >= 3) units.push({ stack: true, key: k, items: arr, score: scoreOf(arr[0]) })
    else arr.forEach((it) => units.push({ stack: false, item: it, score: scoreOf(it) }))
  })
  return units.sort((a, b) => b.score - a.score)
}
function StackCard({ unit, data, t, language, onExpand }) {
  const items = unit.items
  const top = items[0]
  const kind = kindOf(data, top)
  const name = (top.entities && top.entities.repo) || label(kind, language)
  return jsxs('button', { type: 'button', className: 'rd-obj rd-task-card rd-stackcard', onClick: onExpand, children: [
    jsx('span', { className: 'rd-task-icon', children: jsx(TaskIcon, { task: top, kind }) }),
    jsxs('span', { className: 'rd-task-body', children: [
      jsxs('span', { className: 'rd-task-eyebrow', children: [name, jsx('span', { className: 'rd-stackn', children: String(items.length) })] }),
      jsx('span', { className: 'rd-task-title', children: top.title }),
      items[1] ? jsx('span', { className: 'rd-task-summary', children: items[1].title }) : null,
    ] }),
    jsx('span', { className: 'rd-stackmore', children: `${t.stackMore(items.length)} ›` }),
  ] })
}

/* ---- drawer & its parts (kept: full detail + proposal actions) ---- */
function Context({ context, t }) {
  if (!context || !(context.sender || context.excerpt)) return null
  const head = [context.sender, context.when, context.count > 1 ? `${context.count} msgs` : null].filter(Boolean).join(' · ')
  return jsxs('div', { className: 'rd-context text-xs', children: [
    jsxs('div', { className: 'mb-1', style: { color: 'var(--rd-sub)' }, children: [jsx('b', { children: `${t.context}: ` }), head] }),
    context.subject ? jsx('div', { style: { fontStyle: 'italic', color: 'var(--rd-dim)' }, children: context.subject }) : null,
    context.excerpt ? jsx('blockquote', { className: 'mt-1 pl-2', style: { borderLeft: '2px solid var(--rd-line)', color: 'var(--rd-sub)' }, children: context.excerpt }) : null,
  ] })
}

function Proposal({ proposal, t, onFeedback }) {
  const [busy, setBusy] = useState(false)
  const [detail, setDetail] = useState('')
  const options = proposal.options && proposal.options.length ? proposal.options : [{ id: 'do', label: t.confirm }, { id: 'no', label: t.dismiss }]
  const act = async (option) => {
    setBusy(true)
    try {
      const result = await post(`/proposals/${proposal.id}/respond`, { option })
      if (result.outcome === 'review' && result.detail) setDetail(result.detail)
      else onFeedback(result)
    } catch (err) { onFeedback({ outcome: 'error', text: String(err && err.message ? err.message : err) }) } finally { setBusy(false) }
  }
  const inFlight = proposal.status === 'waiting' || proposal.status === 'executing' || proposal.status === 'accepted'
  const isNews = proposal.operation === 'inform'
  return jsxs('div', { className: 'rd-proposal', children: [
    jsxs('div', { className: 'flex items-start justify-between gap-2', children: [
      jsxs('div', { children: [jsx('div', { className: 'font-medium', children: isNews ? (proposal.message || proposal.title) : proposal.title }), proposal.reason ? jsx('div', { className: 'text-xs', style: { color: 'var(--rd-sub)' }, children: proposal.reason }) : null] }),
      inFlight ? jsx('span', { className: 'shrink-0 text-[10px]', style: { color: 'var(--rd-dim)' }, children: proposal.status === 'waiting' ? `${t.waiting}${proposal.wait_reason ? ': ' + proposal.wait_reason : ''}` : t.executing }) : null,
    ] }),
    proposal.draft ? jsxs('div', { className: 'mt-1 rounded p-2 text-xs whitespace-pre-wrap', style: { background: 'var(--rd-panel)' }, children: [jsx('b', { children: `${t.draft}: ` }), proposal.draft, proposal.draft_truncated ? '…' : ''] }) : null,
    detail ? jsx('div', { className: 'rd-proposal-detail', children: detail }) : null,
    !inFlight ? jsx('div', { className: 'mt-2 flex flex-wrap gap-1', children: options.slice(0, 3).map((option, index) => jsx(RadarButton, { size: 'sm', variant: index === 0 ? 'default' : 'outline', disabled: busy, onClick: () => act(option.id), children: option.label }, option.id)) }) : null,
  ] })
}

function ActivityDetails({ detail, t }) {
  if (!detail) return null
  const { checklist = [], jobs = [], signals = [], history = [] } = detail
  if (!checklist.length && !jobs.length && !signals.length && !history.length) return null
  return jsxs('div', { className: 'rd-report', children: [
      checklist.length ? jsxs('section', { children: [jsx('h3', { children: t.reportChecklist }), ...checklist.map((item, i) => jsxs('div', { className: 'rd-report-item', children: [
        jsx('b', { children: item.item }),
        jsx('div', { className: 'rd-report-meta', children: item.status || '' }),
        item.note ? jsx('p', { children: item.note }) : null,
      ] }, i))] }) : null,
      history.length ? jsxs('section', { children: [jsx('h3', { children: t.reportProposals }), ...history.map((proposal) => jsxs('div', { className: 'rd-report-item', children: [
        jsx('b', { children: proposal.title }),
        jsx('div', { className: 'rd-report-meta', children: proposal.status }),
        proposal.reason ? jsx('p', { children: proposal.reason }) : null,
      ] }, proposal.id))] }) : null,
      jobs.length ? jsxs('section', { children: [jsx('h3', { children: t.reportJobs }), ...jobs.map((job, i) => jsxs('div', { className: 'rd-report-item', children: [
        jsx('b', { children: job.kind || t.reportJobs }),
        jsx('div', { className: 'rd-report-meta', children: job.status || '' }),
        job.summary || job.error ? jsx('p', { children: job.summary || job.error }) : null,
      ] }, job.id || i))] }) : null,
      signals.length ? jsxs('section', { children: [jsx('h3', { children: t.reportSignals }), ...signals.map((signal, i) => jsxs('div', { className: 'rd-report-item', children: [
        jsx('b', { children: signal.title || signal.kind || t.reportSignals }),
        jsx('div', { className: 'rd-report-meta', children: [signal.kind, signal.occurred_at && String(signal.occurred_at).slice(0, 16), signal.meta && signal.meta.sender].filter(Boolean).join(' · ') }),
        signal.snippet ? jsx('p', { children: signal.snippet }) : null,
      ] }, signal.id || i))] }) : null,
  ] })
}

function artifactValue(value) {
  if (value == null || value === '') return ''
  if (Array.isArray(value)) return value.map(artifactValue).filter(Boolean).join(' · ')
  if (typeof value === 'object') {
    const date = value.day && value.month ? `${value.day} ${value.month}` : ''
    const rest = Object.entries(value).filter(([key]) => !['iso', 'label', ...(date ? ['day', 'month'] : [])].includes(key))
      .map(([, entry]) => artifactValue(entry)).filter(Boolean)
    return [date, ...rest].filter(Boolean).join(' · ')
  }
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  return String(value)
}
function artifactRows(task) {
  return Object.entries(task.artifact || {}).filter(([key, value]) => key !== 'layout' && key !== 'draft' && typeof value !== 'boolean' && artifactValue(value))
}
function ArtifactDetails({ rows, t }) {
  if (!rows.length) return null
  return jsx('div', { className: 'rd-artifact', 'aria-label': t.details, children: rows.map(([key, value]) => jsxs('div', { className: 'rd-artifact-item', children: [
    jsx('span', { className: 'k', children: key.replace(/_/g, ' ') }),
    jsx('span', { className: 'v', children: key === 'days_left' ? t.daysLeft(Number(value)) : artifactValue(value) }),
  ] }, key)) })
}
function Focus({ task, kind, t, language, onClose, onFeedback, onDismiss }) {
  const [msg, setMsg] = useState('')
  const [sending, setSending] = useState(false)
  const [detailsOpen, setDetailsOpen] = useState(false)
  const [moreOpen, setMoreOpen] = useState(false)
  const [composeOpen, setComposeOpen] = useState(false)
  const [fullDetail, setFullDetail] = useState(null)
  const [detailError, setDetailError] = useState('')
  const composeRef = useRef(null)
  const proposals = task.proposals || []
  const artifact = artifactRows(task)
  const hasContext = task.context && (task.context.sender || task.context.excerpt)
  const draft = task.draft && !proposals.some((p) => p.draft) ? task.draft : ''
  const hasActivity = fullDetail && ['checklist', 'jobs', 'signals', 'history'].some((key) => fullDetail[key]?.length)
  const hasDetails = artifact.length || (!proposals.length && hasContext) || (task.entities && task.entities.pr) || draft || hasActivity || detailError
  useEffect(() => {
    let alive = true
    rest(`/tasks/${task.id}`).then((result) => { if (alive) setFullDetail(result) })
      .catch(() => { if (alive) setDetailError(t.reportError) })
    return () => { alive = false }
  }, [task.id])
  const act = (action) => {
    if (action === 'later') { post(`/tasks/${task.id}/action`, { action }).then((r) => onFeedback(r)).catch((e) => onFeedback({ outcome: 'error', text: String(e) })); return }
    onClose(); onDismiss([task.id], action)
  }
  const send = () => {
    const text = msg.trim(); if (!text || sending) return
    setSending(true)
    post(`/tasks/${task.id}/say`, { text }).then(() => { setMsg(''); setComposeOpen(false); onFeedback({ outcome: 'ok', text: t.sent }) })
      .catch((e) => onFeedback({ outcome: 'error', text: String(e) })).finally(() => setSending(false))
  }
  const openCompose = () => { setComposeOpen(true); setTimeout(() => { if (composeRef.current) composeRef.current.focus() }, 0) }
  return jsx('div', { className: 'rd-scrim', onMouseDown: onClose, children:
    jsxs('div', { className: 'rd-focus', onMouseDown: (e) => e.stopPropagation(), children: [
      jsxs('div', { className: 'rd-focus-panel', children: [
        jsxs('div', { className: 'rd-focus-head', children: [
          jsxs('div', { style: { minWidth: 0 }, children: [jsx('div', { className: 'rd-focus-eyebrow', children: `${label(kind, language)} · ${t.status[task.status] || task.status}` }), jsx('div', { className: 'rd-focus-title', children: task.title })] }),
          jsx('button', { className: 'rd-ghost', 'aria-label': t.close, onClick: onClose, children: '✕' }),
        ] }),
        jsxs('div', { className: 'rd-focus-body', children: [
          task.summary ? jsx('p', { className: 'rd-focus-summary', children: task.summary }) : null,
          proposals.length && hasContext ? jsx(Context, { context: task.context, t }) : null,
          proposals.length ? jsxs('section', { children: [jsx('h3', { className: 'rd-focus-section-title', children: t.decisionNeeded }), ...proposals.map((p) => jsx(Proposal, { proposal: p, t, onFeedback }, p.id))] }) : null,
          hasDetails ? jsxs('div', { children: [
            jsxs('button', { type: 'button', className: 'rd-disclosure', 'aria-expanded': detailsOpen, onClick: () => setDetailsOpen(!detailsOpen), children: [jsx('span', { className: 'chev', 'aria-hidden': 'true', children: '›' }), detailsOpen ? t.hideDetails : t.focusDetails] }),
            detailsOpen ? jsxs('div', { className: 'rd-focus-extra', children: [
              artifact.length ? jsx(ArtifactDetails, { rows: artifact, t }) : null,
              !proposals.length && hasContext ? jsx(Context, { context: task.context, t }) : null,
              task.entities && task.entities.pr ? jsx('a', { style: { fontSize: '.8rem', textDecoration: 'underline' }, href: task.entities.pr, target: '_blank', rel: 'noreferrer', children: task.entities.pr }) : null,
              draft ? jsxs('div', { className: 'rd-report-item', children: [jsx('b', { children: t.draft }), jsx('p', { children: draft })] }) : null,
              detailError ? jsx('div', { className: 'rd-report-empty', role: 'alert', children: detailError }) : null,
              jsx(ActivityDetails, { detail: fullDetail, t }),
            ] }) : null,
          ] }) : null,
        ] }),
        jsxs('div', { className: 'rd-focus-footer', children: [
          jsxs('div', { className: 'rd-task-actions', children: [
            !proposals.length ? jsx(RadarButton, { size: 'sm', variant: 'outline', onClick: () => act('done'), children: t.done }) : null,
            jsx(RadarButton, { size: 'sm', variant: 'outline', onClick: () => act('later'), children: t.later }),
            jsx(RadarButton, { size: 'sm', variant: 'ghost', 'aria-expanded': moreOpen, onClick: () => setMoreOpen(!moreOpen), children: `${t.moreActions} ⋯` }),
          ] }),
          moreOpen ? jsxs('div', { className: 'rd-more-actions', children: [
            proposals.length ? jsx(RadarButton, { size: 'sm', variant: 'ghost', onClick: () => act('done'), children: t.done }) : null,
            jsx(RadarButton, { size: 'sm', variant: 'ghost', onClick: () => act('mute'), children: t.mute }),
          ] }) : null,
          jsxs('div', { className: 'rd-compose', children: [
            !composeOpen ? jsx('button', { type: 'button', className: 'rd-compose-trigger', onClick: openCompose, children: t.messageHermes }) : null,
            composeOpen ? jsx('textarea', { ref: composeRef, 'aria-label': t.messageHermes, placeholder: t.composePlaceholder, value: msg, onChange: (e) => setMsg(e.target.value), onKeyDown: (e) => { if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') send() } }) : null,
            composeOpen ? jsxs('div', { className: 'row', children: [jsx(RadarButton, { size: 'sm', variant: 'ghost', onClick: () => setComposeOpen(false), children: t.rulesCancel }), jsx(RadarButton, { size: 'sm', disabled: sending || !msg.trim(), onClick: send, children: t.send })] }) : null,
          ] }),
        ] }),
      ] }),
    ] }) })
}

/* ---- info modal: a rule or a pattern opened for its full detail ---- */
function InfoModal({ info, onClose }) {
  if (!info) return null
  return jsx('div', { className: 'rd-scrim', onMouseDown: onClose, children:
    jsxs('div', { className: 'rd-info', onMouseDown: (e) => e.stopPropagation(), children: [
      jsxs('div', { className: 'rd-info-head', children: [
        jsxs('div', { style: { minWidth: 0 }, children: [
          jsxs('div', { className: 'rd-info-eyebrow', children: [info.dot ? jsx('span', { style: { width: '8px', height: '8px', borderRadius: '3px', background: info.dot, display: 'inline-block' } }) : null, info.eyebrow] }),
          jsx('div', { className: 'rd-info-title', children: info.title }),
        ] }),
        jsx('button', { className: 'rd-ghost', 'aria-label': 'Cerrar', onClick: onClose, children: '✕' }),
      ] }),
      jsx('div', { className: 'rd-info-body', children: (info.rows || []).filter((r) => r && r.v).map((r, i) => jsxs('div', { className: 'rd-info-row', children: [jsx('span', { className: 'k', children: r.k }), jsx('span', { className: 'v', children: r.v })] }, i)) }),
      info.actions && info.actions.length ? jsx('div', { className: 'rd-info-foot', children: info.actions.map((a, i) => jsx(RadarButton, { size: 'sm', variant: a.variant || 'outline', onClick: a.onClick, children: a.label }, i)) }) : null,
    ] }) })
}

/* ---- rail ---- */
function ruleLabel(p) {
  const s = p.scope || {}
  // A bot relayed from one address is named by its display name, so show it beside the address it comes from.
  return (s.sender && s.sender_name ? `${s.sender} (${s.sender_name})` : s.sender || s.sender_name)
    || s.repo || s.project || s.subject_stem || p.instruction || p.summary || '—'
}
const RULE_SCOPE_FIELDS = ['sender', 'sender_name', 'account', 'subject_stem', 'kind', 'source_kind', 'message_type', 'project', 'repo']
function ruleTitle(p) {
  if (p.title && p.title.trim()) return p.title.trim()
  const firstLine = String(p.instruction || p.summary || '').trim().split('\n')[0]
  const firstClause = firstLine.split(/[:.;]/)[0].trim()
  const words = firstClause.split(/\s+/)
  return words.length > 7 ? `${words.slice(0, 7).join(' ')}…` : firstClause || ruleLabel(p)
}
const RULE_ACTION_PATHS = {
  edit: ['M4 20h4L19 9l-4-4L4 16z', 'M13.5 6.5l4 4'],
  remove: ['M4 7h16', 'M9 7V4h6v3', 'M6 7l1 13h10l1-13', 'M10 10v7', 'M14 10v7'],
  confirm: ['M4 12l5 5L20 6'],
  expand: ['M6 9l6 6 6-6'],
  collapse: ['M6 15l6-6 6 6'],
}
function RuleActionIcon({ name }) {
  return jsx('svg', { viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.7, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': 'true', children:
    RULE_ACTION_PATHS[name].map((d, i) => jsx('path', { d }, i)) })
}
function Preferences({ preferences, t, onFeedback }) {
  const [search, setSearch] = useState('')
  const [editing, setEditing] = useState(null)
  const [title, setTitle] = useState('')
  const [instruction, setInstruction] = useState('')
  const [expandedRules, setExpandedRules] = useState({})
  const [effect, setEffect] = useState('prefer')
  const [dimension, setDimension] = useState('notification')
  const [scopes, setScopes] = useState([])
  const [exceptions, setExceptions] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [confirmRemove, setConfirmRemove] = useState(null)
  const editorRef = useRef(null)
  const reset = () => { setEditing(null); setTitle(''); setInstruction(''); setEffect('prefer'); setDimension('notification'); setScopes([]); setExceptions([]); setError(''); setConfirmRemove(null) }
  const edit = (p) => {
    setEditing({ id: p.id, version: p.version }); setTitle(ruleTitle(p)); setInstruction(p.instruction || ''); setEffect(p.effect || 'silent')
    setDimension(p.dimension || 'notification'); setScopes(Object.entries(p.scope || {}).map(([field, value]) => ({ field, value })))
    setExceptions(p.exceptions || []); setError(''); setConfirmRemove(null)
    setTimeout(() => editorRef.current && editorRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' }), 0)
  }
  const updateScope = (index, patch) => setScopes((old) => old.map((row, i) => i === index ? { ...row, ...patch } : row))
  const addScope = () => {
    const field = RULE_SCOPE_FIELDS.find((f) => !scopes.some((row) => row.field === f))
    if (field) setScopes((old) => [...old, { field, value: '' }])
  }
  const save = async () => {
    if (!title.trim()) { setError(t.rulesTitleRequired); return }
    if (!instruction.trim()) { setError(t.rulesInstructionRequired); return }
    const scope = {}
    for (const row of scopes) {
      if (!row.value.trim() || scope[row.field]) { setError(t.rulesConditionError); return }
      scope[row.field] = row.value.trim()
    }
    if (preferences.some((p) => p.id !== editing?.id && p.effect === effect && (p.dimension || 'notification') === dimension &&
      JSON.stringify(Object.entries(p.scope || {}).sort()) === JSON.stringify(Object.entries(scope).sort()))) { setError(t.rulesDuplicate); return }
    setBusy(true); setError('')
    try {
      const body = { title: title.trim(), instruction: instruction.trim(), effect, dimension, scope, exceptions }
      if (editing) await put(`/preferences/${editing.id}`, { ...body, expected_version: editing.version })
      else await post('/preferences', body)
      onFeedback({ outcome: 'ok', text: editing ? t.rulesUpdated : t.rulesSaved })
      reset()
    } catch (err) { setError(String(err && err.message ? err.message : err)) } finally { setBusy(false) }
  }
  const remove = async (p) => {
    if (confirmRemove !== p.id) { setConfirmRemove(p.id); return }
    setBusy(true); setError('')
    try { await post(`/preferences/${p.id}/forget`, {}); if (editing && editing.id === p.id) reset(); onFeedback({ outcome: 'ok', text: t.rulesDeleted }); setConfirmRemove(null) }
    catch (err) { setError(String(err && err.message ? err.message : err)) } finally { setBusy(false) }
  }
  const needle = search.trim().toLowerCase()
  const visible = preferences.filter((p) => !needle || [p.title, p.instruction, p.effect, p.dimension, ruleLabel(p), ...Object.values(p.scope || {})].join(' ').toLowerCase().includes(needle))
  return jsxs('div', { className: 'rd-rules-layout', children: [
    jsxs('section', { className: 'rd-rules-list', children: [
      jsxs('div', { className: 'rd-rules-lead', children: [jsx('p', { children: t.rulesIntro }), jsx(RadarButton, { variant: 'outline', onClick: () => { reset(); setTimeout(() => editorRef.current && editorRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' }), 0) }, children: `+ ${t.rulesNew}` })] }),
      jsx('input', { className: 'rd-input rd-rule-search', type: 'search', 'aria-label': t.rulesSearch, placeholder: t.rulesSearch, value: search, onChange: (e) => setSearch(e.target.value) }),
      visible.length ? visible.map((p) => jsxs('article', { className: 'rd-rule-row', children: [
        jsxs('div', { className: 'rd-rule-heading', children: [
          jsxs('div', { className: 'rd-rule-identity', children: [
            jsxs('div', { className: 'rd-rule-meta', children: [
              jsx('span', { className: 'rd-rule-effect', children: t.effects[p.effect] || p.effect }),
              jsx('span', { children: t.rulesDimensionNames[p.dimension] || p.dimension || t.rulesDimensionNames.notification }),
              p.origin ? jsx('span', { children: (t.originMap && t.originMap[p.origin]) || p.origin }) : null,
              ...Object.entries(p.scope || {}).map(([field, value]) => jsx('span', { children: `${t.rulesScopeNames[field] || field}: ${value}` }, field)),
              !Object.keys(p.scope || {}).length ? jsx('span', { children: t.rulesAll }) : null,
            ] }),
            jsx('h3', { className: 'rd-rule-title', children: ruleTitle(p) }),
          ] }),
          jsxs('div', { className: 'rd-rule-actions', children: [
            jsx('button', { type: 'button', className: 'rd-rule-icon-button', title: t.rulesEdit, 'aria-label': t.rulesEdit, onClick: () => edit(p), children: jsx(RuleActionIcon, { name: 'edit' }) }),
            jsx('button', { type: 'button', className: 'rd-rule-icon-button', title: confirmRemove === p.id ? t.rulesDeleteConfirm : t.rulesDelete, 'aria-label': confirmRemove === p.id ? t.rulesDeleteConfirm : t.rulesDelete, 'data-confirm': confirmRemove === p.id ? 'true' : 'false', disabled: busy, onClick: () => remove(p), children: jsx(RuleActionIcon, { name: confirmRemove === p.id ? 'confirm' : 'remove' }) }),
            jsx('button', { type: 'button', className: 'rd-rule-icon-button', title: expandedRules[p.id] ? t.rulesCollapse : t.rulesExpand, 'aria-label': expandedRules[p.id] ? t.rulesCollapse : t.rulesExpand, 'aria-expanded': !!expandedRules[p.id], 'aria-controls': `rd-rule-prompt-${p.id}`, onClick: () => setExpandedRules((old) => ({ ...old, [p.id]: !old[p.id] })), children: jsx(RuleActionIcon, { name: expandedRules[p.id] ? 'collapse' : 'expand' }) }),
          ] }),
        ] }),
        jsx('p', { id: `rd-rule-prompt-${p.id}`, className: 'rd-rule-prompt', 'data-expanded': expandedRules[p.id] ? 'true' : 'false', children: p.instruction || p.summary || '' }),
      ] }, p.id)) : jsx('div', { className: 'rd-rules-empty', children: needle ? t.rulesNoMatch : t.rulesNone }),
    ] }),
    jsxs('section', { className: 'rd-rule-editor', ref: editorRef, children: [
      jsxs('div', { className: 'rd-editor-head', children: [jsx('h2', { children: editing ? t.rulesEdit : t.rulesNew }), editing ? jsx(RadarButton, { variant: 'ghost', onClick: reset, children: t.rulesCancel }) : null] }),
      jsxs('label', { className: 'rd-field', children: [jsx('span', { children: t.rulesTitle }), jsx('input', { className: 'rd-input', type: 'text', maxLength: 120, value: title, onChange: (e) => setTitle(e.target.value), placeholder: t.rulesTitlePlaceholder })] }),
      jsxs('label', { className: 'rd-field', children: [jsx('span', { children: t.rulesInstruction }), jsx('textarea', { className: 'rd-input', rows: 5, maxLength: 2000, value: instruction, onChange: (e) => setInstruction(e.target.value), placeholder: t.rulesPromptPlaceholder })] }),
      jsxs('fieldset', { className: 'rd-effect-field', children: [jsx('legend', { children: t.rulesEffect }), jsx('div', { className: 'rd-effect-grid', children: Object.keys(t.effects).map((key) => jsxs('label', { className: 'rd-effect-option', 'data-selected': effect === key ? 'true' : 'false', children: [jsx('input', { type: 'radio', name: 'radar-rule-effect', value: key, checked: effect === key, onChange: () => setEffect(key) }), jsxs('span', { children: [jsx('b', { children: t.effects[key] }), jsx('small', { children: t.rulesEffectHelp[key] })] })] }, key)) })] }),
      jsxs('label', { className: 'rd-field', children: [jsx('span', { children: t.rulesDimension }), jsx('select', { className: 'rd-input', value: dimension, onChange: (e) => setDimension(e.target.value), children: Object.keys(t.rulesDimensionNames).map((key) => jsx('option', { value: key, children: t.rulesDimensionNames[key] }, key)) })] }),
      jsxs('fieldset', { className: 'rd-scope-field', children: [jsx('legend', { children: t.rulesConditions }), scopes.length ? scopes.map((row, index) => jsxs('div', { className: 'rd-scope-row', children: [
        jsx('select', { className: 'rd-input', 'aria-label': t.rulesConditions, value: row.field, onChange: (e) => updateScope(index, { field: e.target.value }), children: RULE_SCOPE_FIELDS.map((field) => jsx('option', { value: field, children: t.rulesScopeNames[field] || field }, field)) }),
        jsx('input', { className: 'rd-input', 'aria-label': t.rulesScopeNames[row.field] || row.field, value: row.value, onChange: (e) => updateScope(index, { value: e.target.value }) }),
        jsx('button', { type: 'button', className: 'rd-scope-remove', 'aria-label': t.rulesRemoveCondition, onClick: () => setScopes((old) => old.filter((_, i) => i !== index)), children: '×' }),
      ] }, index)) : jsx('p', { className: 'rd-scope-all', children: t.rulesAll }),
      scopes.length < RULE_SCOPE_FIELDS.length ? jsx(RadarButton, { variant: 'ghost', onClick: addScope, children: `+ ${t.rulesAddCondition}` }) : null] }),
      effect === 'silent' && !scopes.length ? jsx('p', { className: 'rd-global-warning', children: t.rulesGlobalSilence }) : null,
      error ? jsx('div', { className: 'rd-form-error', role: 'alert', children: error }) : null,
      jsx(RadarButton, { disabled: busy, onClick: save, children: t.save }),
    ] }),
  ] })
}
function Suggestions({ suggestions, t, onFeedback }) {
  if (!suggestions.length) return null
  return jsx('div', { style: { display: 'flex', flexDirection: 'column', gap: '10px' }, children: suggestions.map((p) => jsxs('div', { className: 'rd-sug', children: [
    jsx('span', { className: 'k', children: t.suggestions }),
    jsx('p', { children: p.instruction || p.summary }),
    jsxs('div', { style: { display: 'flex', gap: '7px' }, children: [
      jsx(RadarButton, { size: 'sm', onClick: () => post(`/preferences/${p.id}/confirm`, {}).then((r) => onFeedback({ outcome: 'ok', text: (r && r.summary) || '' })).catch((e) => onFeedback({ outcome: 'error', text: String(e) })), children: t.confirm }),
      jsx(RadarButton, { size: 'sm', variant: 'outline', onClick: () => post(`/preferences/${p.id}/forget`, {}).catch(() => {}), children: t.dismiss }),
    ] }),
  ] }, p.id)) })
}
function Patterns({ patterns, t, onFeedback, onInspect }) {
  if (!patterns.length) return null
  const inspect = (p) => onInspect({
    eyebrow: t.patterns, title: p.name || p.summary || '—',
    rows: [
      { k: t.details, v: p.description || p.summary || '' },
      { k: t.stateLabel, v: p.status || '' },
    ],
    actions: (p.status === 'proposed' || p.status === 'candidate')
      ? [{ label: t.dismiss, variant: 'outline', onClick: () => { post(`/patterns/${p.id}/dismiss`, {}).then(onFeedback).catch(() => {}); onInspect(null) } }]
      : [],
  })
  return jsxs('div', { className: 'rd-card', children: [
    jsx('h4', { children: t.patterns }),
    patterns.slice(0, 8).map((p) => jsxs('button', { type: 'button', className: 'rd-rulebtn', title: p.summary || p.description || '', onClick: () => inspect(p), children: [
      jsx('span', { className: 'nm', children: p.name || p.summary }),
      (p.status === 'proposed' || p.status === 'candidate') ? jsx('span', { className: 'ef', children: t.suggestions }) : null,
      jsx('span', { className: 'ca', children: '›' }),
    ] }, p.id)),
  ] })
}

function RadarPage() {
  const { data, isLoading, error, refetch } = useBoard()
  const [tab, setTab] = useState('tasks')
  const onTabKey = (e) => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return
    e.preventDefault()
    const next = e.key === 'Home' ? 'tasks' : e.key === 'End' ? 'rules' : tab === 'tasks' ? 'rules' : 'tasks'
    setTab(next)
    requestAnimationFrame(() => { const target = document.getElementById(`radar-tab-${next}`); if (target) target.focus() })
  }
  const [selectedId, setSelectedId] = useState(null)
  const [info, setInfo] = useState(null)
  const [feedback, setFeedback] = useState(null)
  const [sel, setSel] = useState(() => new Set())
  const [leaving, setLeaving] = useState(() => new Set())
  const [marq, setMarq] = useState(null)
  const [expanded, setExpanded] = useState(() => new Set())
  const toggleExpand = (k) => setExpanded((p) => { const n = new Set(p); n.has(k) ? n.delete(k) : n.add(k); return n })
  const bentoRef = useRef(null)
  const drag = useRef(null)
  const language = data && data.language && TEXT[data.language] ? data.language : 'es'
  const t = TEXT[language]
  const tasks = (data && data.tasks) || []
  const taskIds = tasks.map((x) => x.id).join(',')
  useEffect(() => {  // forget selection/exit-animation for tasks that are gone
    const live = new Set(tasks.map((x) => x.id))
    setSel((p) => { const n = new Set([...p].filter((id) => live.has(id))); return n.size === p.size ? p : n })
    setLeaving((p) => { const n = new Set([...p].filter((id) => live.has(id))); return n.size === p.size ? p : n })
  }, [taskIds])
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') { setInfo((i) => (i ? null : i)); setSelectedId((cur) => { if (cur) return null; setSel(new Set()); return cur }) } }
    window.addEventListener('keydown', onKey); return () => window.removeEventListener('keydown', onKey)
  }, [])
  const selected = useMemo(() => tasks.find((task) => task.id === selectedId) || null, [tasks, selectedId])
  const groups = useMemo(() => STATUS_ORDER.map((s) => [s, tasks.filter((task) => task.status === s).sort((a, b) => scoreOf(b) - scoreOf(a))]).filter(([, items]) => items.length), [tasks])
  const onFeedback = (result) => {
    if (!result) return
    const suffix = result.job_id ? '' : result.waiting_reason ? ` (${t.waiting}: ${result.waiting_reason})` : ''
    setFeedback({ err: result.outcome === 'error', text: (result.outcome === 'error' ? t.error : '') + (result.text || '') + suffix })
  }
  const toggle = (id) => setSel((p) => { const n = new Set(p); n.has(id) ? n.delete(id) : n.add(id); return n })
  const dismiss = (ids, action) => {
    if (!ids.length) return
    setSel(new Set())
    if (action !== 'later') setLeaving((p) => { const n = new Set(p); ids.forEach((i) => n.add(i)); return n })
    const call = ids.length > 1 ? post('/tasks/batch', { ids, action }) : post(`/tasks/${ids[0]}/action`, { action })
    call.then((r) => { if (ids.length > 1) onFeedback({ outcome: 'ok', text: `${(r && r.applied) || ids.length} ${action === 'done' ? t.doneN : action === 'mute' ? t.muteN : t.laterN}` }); else onFeedback(r) })
      .catch((e) => { if (action !== 'later') setLeaving((p) => { const n = new Set(p); ids.forEach((i) => n.delete(i)); return n }); onFeedback({ outcome: 'error', text: String(e) }) })
  }
  const onDown = (e) => {
    if (e.button !== 0 || !e.target.closest || e.target.closest('.rd-obj') || e.target.closest('.rd-batchbar') || e.target.closest('.rd-stackcard') || e.target.closest('.rd-collapse')) return
    const host = bentoRef.current; if (!host) return
    const rect = host.getBoundingClientRect()
    const base = e.shiftKey ? new Set(sel) : new Set()
    drag.current = { x0: e.clientX - rect.left, y0: e.clientY - rect.top, rect, base, moved: false, shift: e.shiftKey }
    if (!e.shiftKey) setSel(new Set())
    const move = (ev) => {
      const d = drag.current; if (!d) return
      const x1 = ev.clientX - d.rect.left, y1 = ev.clientY - d.rect.top
      if (Math.abs(x1 - d.x0) + Math.abs(y1 - d.y0) > 4) d.moved = true
      const box = { l: Math.min(d.x0, x1), t: Math.min(d.y0, y1), r: Math.max(d.x0, x1), b: Math.max(d.y0, y1) }
      setMarq(box)
      const next = new Set(d.base)
      host.querySelectorAll('.rd-obj[data-id]').forEach((el) => {
        const r = el.getBoundingClientRect()
        if (r.left - d.rect.left < box.r && r.right - d.rect.left > box.l && r.top - d.rect.top < box.b && r.bottom - d.rect.top > box.t) next.add(el.getAttribute('data-id'))
      })
      setSel(next)
    }
    const up = () => {
      window.removeEventListener('mousemove', move); window.removeEventListener('mouseup', up)
      const d = drag.current; drag.current = null; setMarq(null)
      if (d && !d.moved && !d.shift) setSel(new Set())
    }
    window.addEventListener('mousemove', move); window.addEventListener('mouseup', up)
  }
  if (isLoading && !data) return jsx('div', { className: 'rd-root', children: jsx('div', { style: { padding: '18px' }, children: jsx(Skeleton, { className: 'h-6 w-48' }) }) })
  if (error && !data) return jsx('div', { className: 'rd-root', children: jsx('div', { style: { padding: '18px', color: 'var(--rd-sub)' }, children: t.error + String(error.message || error) }) })
  const stats = (data && data.stats) || {}
  const youHave = (groups.find((g) => g[0] === 'needs_user') || [null, []])[1].length
  return jsxs('div', { className: 'rd-root', children: [
    jsxs('header', { className: 'rd-head', children: [
      jsxs('nav', { className: 'rd-tabs', role: 'tablist', 'aria-label': t.title, onKeyDown: onTabKey, children: [
        jsxs('button', { type: 'button', id: 'radar-tab-tasks', role: 'tab', 'aria-controls': 'radar-panel-tasks', 'aria-selected': tab === 'tasks', className: 'rd-tab', onClick: () => setTab('tasks'), children: [t.taskTab, jsx('span', { children: String(tasks.length) })] }),
        jsxs('button', { type: 'button', id: 'radar-tab-rules', role: 'tab', 'aria-controls': 'radar-panel-rules', 'aria-selected': tab === 'rules', className: 'rd-tab', onClick: () => setTab('rules'), children: [t.rulesTab, jsx('span', { children: String((data && data.preferences || []).length) })] }),
      ] }),
      jsx('div', { className: 'rd-actions', children: jsx('button', { className: 'rd-ghost', onClick: () => refetch(), children: t.refresh }) }),
    ] }),
    feedback && feedback.text ? jsx('div', { className: cn('rd-banner', feedback.err && 'err'), children: feedback.text }) : null,
    jsx(ScrollArea, { className: 'min-h-0 flex-1', children: tab === 'tasks' ? jsxs('div', { className: 'rd-board', id: 'radar-panel-tasks', role: 'tabpanel', 'aria-labelledby': 'radar-tab-tasks', children: [
      jsxs('div', { className: 'rd-summary', children: [
        jsxs('div', { className: 'rd-summary-item', children: [jsx('b', { children: String(youHave) }), jsx('span', { children: t.youHave })] }),
        jsxs('div', { className: 'rd-summary-item', children: [jsx('b', { children: String(stats.tasks_open || 0) }), jsx('span', { children: t.tasks })] }),
        jsxs('div', { className: 'rd-summary-item', children: [jsx('b', { children: String(stats.jobs_running || 0) }), jsx('span', { children: t.working })] }),
      ] }),
      jsx('p', { className: 'rd-page-hint', children: t.tasksHint }),
      jsxs('div', { className: 'rd-bento', ref: bentoRef, onMouseDown: onDown, children: [
        tasks.length ? groups.flatMap(([s, items]) => {
          const renderCard = (task) => jsx(Card, { task, kind: kindOf(data, task), t, language, selected: selected && selected.id === task.id, checked: sel.has(task.id), leaving: leaving.has(task.id), onSelect: setSelectedId, onToggle: toggle }, task.id)
          const header = jsxs('div', { className: 'rd-secrow', children: [jsx('span', { className: 'l', children: t.status[s] || s }), jsx('span', { className: 'ln' }), jsx('span', { className: 'c', children: String(items.length) })] }, `h-${s}`)
          if (s === 'needs_user') return [header, ...items.map(renderCard)]  // what matters most is never hidden in a stack
          const out = [header]
          makeUnits(items).forEach((u) => {
            if (!u.stack) { out.push(renderCard(u.item)); return }
            const key = `${s}:${u.key}`
            if (!expanded.has(key)) { out.push(jsx(StackCard, { unit: u, data, t, language, onExpand: () => toggleExpand(key) }, `stack-${key}`)); return }
            u.items.forEach((it) => out.push(renderCard(it)))
            out.push(jsx('button', { type: 'button', className: cn('rd-collapse', 'rd-md'), onClick: () => toggleExpand(key), children: `⤺ ${t.stackCollapse(u.items.length)}` }, `col-${key}`))
          })
          return out
        }) : jsxs('div', { className: 'rd-empty', children: [jsx('div', { className: 't', children: t.empty }), jsx('div', { className: 'h', children: t.emptyHint })] }),
        marq ? jsx('div', { className: 'rd-marquee', style: { left: marq.l, top: marq.t, width: marq.r - marq.l, height: marq.b - marq.t } }) : null,
      ] }),
    ] }) : jsxs('div', { className: 'rd-rules-page', id: 'radar-panel-rules', role: 'tabpanel', 'aria-labelledby': 'radar-tab-rules', children: [
      jsx(Preferences, { preferences: (data && data.preferences) || [], t, onFeedback }),
      jsxs('div', { className: 'rd-rules-supplement', children: [
        jsx(Suggestions, { suggestions: (data && data.suggestions) || [], t, onFeedback }),
        jsx(Patterns, { patterns: (data && data.patterns) || [], t, onFeedback, onInspect: setInfo }),
      ] }),
    ] }) }),
    tab === 'tasks' && sel.size ? jsxs('div', { className: 'rd-batchbar', children: [
      jsxs('b', { children: [String(sel.size), ' ', t.selected] }),
      jsx('button', { onClick: () => dismiss([...sel], 'done'), children: t.done }),
      jsx('button', { onClick: () => dismiss([...sel], 'mute'), children: t.mute }),
      jsx('button', { onClick: () => dismiss([...sel], 'later'), children: t.later }),
      jsx('button', { className: 'x', title: t.clearSel, onClick: () => setSel(new Set()), children: '✕' }),
    ] }) : null,
    selected ? jsx(Focus, { task: selected, kind: kindOf(data, selected), t, language, onClose: () => setSelectedId(null), onFeedback, onDismiss: dismiss }, selected.id) : null,
    info ? jsx(InfoModal, { info, onClose: () => setInfo(null) }) : null,
  ] })
}

/* wire the shimmed data layer */
rest = _restImpl;

/* inject the shared stylesheet (same CSS as the desktop panel) */
try {
  if (!document.querySelector("style[data-radar-web]")) {
    var _s = document.createElement("style");
    _s.setAttribute("data-radar-web", "1");
    _s.textContent = STYLE;
    document.head.appendChild(_s);
  }
} catch (e) {}

if (window.__HERMES_PLUGINS__) window.__HERMES_PLUGINS__.register("hermes-proactive-radar", RadarPage);

})();
