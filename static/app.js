'use strict';

const $ = (selector, root = document) => root.querySelector(selector);
const main = $('#main');
const dialog = $('#source-dialog');
let sourceTriggerIndex = -1;
const state = { token: '', saved: [], session: null, question: '', kind: 'graduation', profile: null, editing: false, route: 0 };
const statusNames = { met: '满足', unmet: '不满足', missing: '未提供', unresolved: '待确认' };
const statusIcons = { met: '✓', unmet: '×', missing: '!', unresolved: '·' };
const examples = { graduation: '计算机科学硕士毕业需要多少学分，还需要满足哪些条件？', exchange: '我是否符合欧洲示例海外交换项目的申请要求？' };
const englishExamples = { graduation: 'How many credits do I need to graduate from the MSc Computer Science programme, and what other requirements apply?', exchange: 'Am I eligible for the sample European overseas exchange programme?' };
const defaultProfile = { degree: '硕士', programme: '计算机科学', intake: 2024, credits: 30, required_course: 'yes', project: 'unknown', gpa: 3.4, overall: 7, listening: 7, reading: 7, speaking: 6.5, writing: null, language_exempt: false };
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
const e = escapeHTML;
const date = value => `<time datetime="${e(value)}">${new Intl.DateTimeFormat(I18n.language, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))}</time>`;
const badge = (status, text) => `<span class="badge ${status}"><span aria-hidden="true">${statusIcons[status] || '·'}</span> ${e(text || statusNames[status])}</span>`;
const unresolved = s => s.checks.filter(c => ['missing', 'unresolved'].includes(c.status));
const isSaved = s => state.saved.some(r => r.id === s.id);

async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': state.token }, body: JSON.stringify(body) });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `请求未完成（${response.status}）`);
  return result;
}

function toast(message) {
  const el = $('#toast');
  el.textContent = message;
  el.classList.add('visible');
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove('visible'), 4500);
}

function nav(view) {
  const labels = { home: '开始核查', profile: '确认学生信息', result: '条件与证据', review: '核查摘要', saved: '已保存的核查', help: '使用指南' };
  $('#breadcrumb').textContent = `工作空间 / ${labels[view] || '开始核查'}`;
  document.title = `${labels[view] || 'Policy-Assist'} · Policy-Assist`;
  document.querySelectorAll('[data-nav]').forEach(link => {
    const active = link.dataset.nav === (['profile', 'result', 'review'].includes(view) ? 'home' : view);
    link.classList.toggle('active', active);
    if (active) link.setAttribute('aria-current', 'page'); else link.removeAttribute('aria-current');
  });
}

function steps(current) {
  return `<ol class="steps" aria-label="核查流程">${['提出问题', '确认背景', '核对条件与证据', '保存核查'].map((label, i) => `<li class="${i === current ? 'current' : ''}" ${i === current ? 'aria-current="step"' : ''}>${label}</li>`).join('')}</ol>`;
}

function home() {
  main.innerHTML = `<section class="hero"><div class="eyebrow">A little clarity, a better decision</div><div class="hero-heading"><h1>学业政策有点复杂，<br><em>我们一起理清楚。</em></h1><p>从你的具体问题出发，找到适用条件、容易遗漏的例外和原文依据。<br>每一步核查，都留下可以回看的证据。</p></div><div class="hero-meta"><span>结合学生背景</span><span>逐条追溯原文</span><span>保留未决问题</span></div></section>
    <form id="question-form" class="question-card"><div class="card-caption"><h2><label for="question">你想了解什么？</label></h2><small>01 / 从一个问题开始</small></div><textarea id="question" name="question" minlength="2" maxlength="1000" required placeholder="例如：我的毕业学分够了，是否还需要完成必修课和毕业项目？" aria-describedby="question-hint">${e(state.question)}</textarea><div id="question-error" class="error" role="alert"></div><div class="question-bottom"><span id="question-hint" class="hint">当前支持：毕业学分 · 海外交换资格<br>以下为教学示例，不连接学校官方政策库。</span><button class="primary" type="submit">开始核查 <span aria-hidden="true">↗</span></button></div></form>
    <div class="section-heading"><h2>也可以从这些问题开始</h2><span>选择示例后，可继续修改问题</span></div><div class="example-grid"><button class="example" data-action="example" data-kind="graduation"><span class="example-icon" aria-hidden="true">▱</span><span class="overline">GRADUATION</span><h3>我的毕业要求，都满足了吗？</h3><p>核对学分、必修课程与毕业项目，避免遗漏附加条件。</p><span class="example-action">使用毕业核查示例 <span aria-hidden="true">↗</span></span></button><button class="example" data-action="example" data-kind="exchange"><span class="example-icon" aria-hidden="true">↗</span><span class="overline">OVERSEAS EXCHANGE</span><h3>我可以申请这个交换项目吗？</h3><p>对照绩点与语言门槛，辨别校级与接收院校要求。</p><span class="example-action">使用交换核查示例 <span aria-hidden="true">↗</span></span></button></div>
    <div class="process-strip">${[['01', '先确认，适用于谁', '专业、学位和入学年份决定政策范围。'], ['02', '看条件，也看出处', '原文、版本、发布单位一起核对。'], ['03', '把待办，一起留下', '保存证据和仍需向学院确认的问题。']].map(([n, t, p]) => `<div class="process-step"><span class="process-number">${n}</span><div><h3>${t}</h3><p>${p}</p></div></div>`).join('')}</div>`;
}

function selectField(name, label, options, value, hint = '') {
  return `<label class="field">${e(label)}<select name="${name}" required>${options.map(([v, t]) => `<option value="${e(v)}" ${String(value) === String(v) ? 'selected' : ''}>${e(t)}</option>`).join('')}</select>${hint ? `<small>${hint}</small>` : ''}</label>`;
}

function numberField(name, label, value, min, max, step = '.5') {
  return `<label class="field">${e(label)}<input name="${name}" type="number" min="${min}" max="${max}" step="${step}" value="${e(value)}" placeholder="未提供" inputmode="decimal" ${name === 'intake' ? 'required' : ''}><small>${min}–${max}${name === 'gpa' ? '（4.0 制）' : ''}</small></label>`;
}

function profile() {
  const p = state.profile || { ...defaultProfile };
  main.innerHTML = `${steps(1)}<div class="page-title"><div><h1>${state.editing ? '更新背景，重新核查。' : '先确认，这份政策适用于你。'}</h1><p>以下示例信息可修改。请确认后再继续，背景不同，适用条件也可能不同。</p></div></div><div class="two-column"><form id="profile-form" class="panel"><fieldset class="form-section"><legend>学生基本信息</legend><div class="field-grid">${selectField('degree', '学位类型', [['硕士','硕士'],['本科','本科'],['其他','其他 / 联合培养']], p.degree)}${selectField('programme', '所属专业', [['计算机科学','计算机科学'],['其他专业','其他专业']], p.programme)}${numberField('intake', '入学年份', p.intake, 2000, 2100, 1)}</div></fieldset>
    ${state.kind === 'graduation' ? `<fieldset class="form-section"><legend>毕业条件</legend><div class="field-grid">${numberField('credits', '已获批准的学分', p.credits, 0, 300, '.5')}${selectField('required_course', '研究方法必修课', [['unknown','尚未确认'],['yes','已完成并通过'],['no','未完成']], p.required_course)}${selectField('project', '毕业项目', [['unknown','尚未确认'],['yes','已完成并通过'],['no','未完成']], p.project)}</div></fieldset>` : `<fieldset class="form-section"><legend>交换申请条件</legend><div class="field-grid">${numberField('gpa', '平均绩点 GPA', p.gpa, 0, 4, '.01')}</div></fieldset><fieldset class="form-section"><legend>语言要求</legend><label class="check-label"><input type="checkbox" name="language_exempt" ${p.language_exempt ? 'checked' : ''}><span>语言要求不适用 / 申请语言豁免<small class="hint">（仍需接收院校书面确认）</small></span></label><div id="language-fields" class="field-grid" ${p.language_exempt ? 'hidden' : ''}>${[['overall','雅思总分'],['listening','听力'],['reading','阅读'],['speaking','口语'],['writing','写作']].map(([key,label]) => numberField(key,label,p[key],0,9)).join('')}</div><p class="hint">单项要求可能高于校级指南，请以适用项目的正式要求为依据。</p></fieldset>`}
    <div id="missing-notice" class="notice" hidden><strong>还有信息未提供</strong><p id="missing-fields"></p><label class="check-label"><input type="checkbox" name="acknowledge_missing"><span>我已确认上述缺失项，继续进行不完整核查。缺失信息不会被视为满足条件。</span></label></div><div id="profile-error" class="error" role="alert"></div><div class="actions spread"><button type="button" class="text-button" data-action="cancel-profile">← ${state.editing ? '返回原核查' : '修改问题'}</button><button type="submit" class="primary">确认背景并核查 <span aria-hidden="true">→</span></button></div></form><aside class="aside-card"><div class="eyebrow">Your question</div><p class="question-quote" data-no-translate>${e(state.question)}</p><hr><h2>为什么需要这些信息？</h2><p>相同的问题，可能因学位、专业、入学年份或申请项目而得到不同结论。</p><ul><li>当前毕业示例覆盖 2024–2026 级计算机科学硕士。</li><li>交换示例覆盖 2024–2026 级本科和硕士，项目适用性仍需核实。</li><li>超出范围时保留未决状态，不推断你不符合资格。</li></ul><p>资料与核查记录保存在服务端，并按当前浏览器身份隔离，不发送至第三方 AI 服务。</p>${state.editing ? '<div class="notice info">重新核查会创建新记录，原有已保存记录不会被覆盖。</div>' : ''}</aside></div>`;
  updateMissing();
}

function profileData(form) {
  const f = new FormData(form);
  const p = { ...defaultProfile, ...(state.profile || {}), degree: f.get('degree'), programme: f.get('programme'), intake: Number(f.get('intake')), language_exempt: f.has('language_exempt') };
  for (const key of ['credits','gpa','overall','listening','reading','speaking','writing']) {
    if (f.has(key)) p[key] = f.get(key) === '' ? null : Number(f.get(key));
  }
  for (const key of ['required_course','project']) if (f.has(key)) p[key] = f.get(key);
  return p;
}

function updateMissing() {
  const form = $('#profile-form');
  if (!form) return;
  if ($('#language-fields')) {
    const exempt = $('[name="language_exempt"]', form).checked;
    $('#language-fields').hidden = exempt;
    $('#language-fields').querySelectorAll('input').forEach(input => { input.disabled = exempt; });
  }
  const p = profileData(form);
  const fields = state.kind === 'graduation' ? [['credits','已获批准的学分'],['required_course','研究方法必修课'],['project','毕业项目']] : [['gpa','平均绩点'], ...(!p.language_exempt ? [['overall','雅思总分'],['listening','听力'],['reading','阅读'],['speaking','口语'],['writing','写作']] : [])];
  const missing = fields.filter(([key]) => p[key] == null || p[key] === 'unknown').map(([,label]) => label);
  $('#missing-notice').hidden = missing.length === 0;
  $('#missing-fields').textContent = missing.join('、');
  const acknowledgement = $('[name="acknowledge_missing"]');
  acknowledgement.required = missing.length > 0;
}

function sourcesFor(check, s) {
  return check.sources.map(id => {
    const src = s.sources.find(source => source.id === id);
    return sourceButton(src, s);
  }).join('');
}

function sourceButton(src, s) {
  const opened = s.opened_sources.includes(src.id);
  return `<button class="source-button ${opened ? 'opened' : ''}" data-action="source" data-source="${e(src.id)}" aria-label="打开原文：${e(src.title)}${opened ? '，已打开' : ''}"><span aria-hidden="true">▤</span> ${e(src.title)}${opened ? ' · 已打开' : ''}</button>`;
}

function context(s) {
  return `<div class="context-bar"><span>已确认背景 <strong>${e(s.profile.degree)} · ${e(s.profile.programme)} · ${e(s.profile.intake)} 级</strong></span><button class="text-button" data-action="edit">编辑背景 ↗</button></div>`;
}

function checks(s) {
  return `<div class="checks">${s.checks.map(c => `<article class="check-row"><h3>${e(c.label)}</h3>${badge(c.status)}<p class="check-detail">你的信息：<strong>${e(c.value)}</strong> <span aria-hidden="true"> / </span> 要求：${e(c.requirement)}</p><div class="source-buttons">${sourcesFor(c,s)}</div></article>`).join('')}</div>`;
}

function verification(s) {
  const opened = s.sources.filter(src => s.opened_sources.includes(src.id)).length;
  return `<aside class="aside-card"><h2>证据核验清单</h2><p>打开原文，核对适用范围和例外条件。</p><div class="progress-track"><progress value="${opened}" max="${s.sources.length}" aria-label="已打开的来源"></progress></div><small>${opened} / ${s.sources.length} 份来源已打开</small><ul class="verification-list">${s.sources.map(src => `<li>${sourceButton(src,s)}<small>${e(src.issuer)} · ${e(src.effective)}</small></li>`).join('')}</ul><p class="hint">“已打开”仅记录阅读动作，不代表已独立核实来源权威性。</p><h2>仍需确认 <span class="badge missing">${unresolved(s).length} 项</span></h2>${unresolved(s).length ? `<ul class="open-list">${unresolved(s).map(c => `<li>${e(c.label)}：${e(c.requirement)}</li>`).join('')}</ul>` : '<p>已填写条件无缺失项，最终资格仍需学院确认。</p>'}<div class="aside-actions"><a class="primary" href="#review/${s.id}">查看核查摘要 →</a>${s.checks.some(c => c.status === 'missing') ? '<button class="secondary" data-action="edit">补充缺失信息</button>' : ''}</div></aside>`;
}

function exceptions(s) {
  const entries = s.kind === 'graduation' ? [['学分够了，为什么仍不能确认毕业？','总学分只是条件之一。研究方法必修课、毕业项目也必须完成；最终资格须由学院审核。'],['转入学分是否可以直接计入？','只有已获学院批准的转入学分才能计入总学分。请核对成绩单及学分认定记录。']] : [['语言豁免不等于自动满足语言条件','需要接收院校的书面确认。选择“语言要求不适用”会保留一项待确认事项，不会自动判定通过。'],['成绩达标后，还需要核对什么？','申请窗口、项目适用范围与当轮名额仍需向国际交流处核实。当前示例未接入实时通知。']];
  return `<div class="section-heading"><h2>别漏掉这些例外条件</h2><span>展开查看</span></div>${entries.map(([title,body]) => `<details class="exception"><summary>${title}</summary><p>${body}</p></details>`).join('')}`;
}

function conflict(s) {
  if (s.kind !== 'exchange') return '';
  return `<section class="conflict-box"><h3>两个来源，单项门槛不同</h3><p>校级指南要求单项 ≥ 6.0，接收院校要求 ≥ 6.5。本次按项目门槛 6.5 作临时对照，但项目适用性尚未确认。</p><p>不能只按发布日期选较新的规则。请向国际交流处确认接收项目，并取得正式答复。</p><button class="secondary" data-action="compare">并排对照两份原文 ↗</button></section>`;
}

function result(s) {
  main.innerHTML = `${steps(2)}<div class="page-title"><div><div class="eyebrow">Your policy check</div><h1>条件，一条一条核对。</h1><p data-no-translate>${e(s.question)}</p></div><a class="text-button" href="#home">开始新核查 ↗</a></div>${context(s)}<div class="two-column"><div><section class="panel answer-panel">${badge('neutral','临时核查结果')}${isSaved(s) ? ' ' + badge('met','已保存') : ''}<h2>${e(s.conclusion)}</h2><p class="hint">生成于 ${date(s.created_at)} · ${s.sources.length} 份示例来源 · 未进行官方认证</p><div class="notice info">已完成问题与背景匹配。接下来请逐条核对条件，并打开来源检查原文。</div><div class="status-legend">${Object.keys(statusNames).map(st => badge(st)).join('')}</div>${checks(s)}</section>${conflict(s)}${exceptions(s)}</div>${verification(s)}</div>`;
}

function review(s) {
  const n = unresolved(s).length;
  main.innerHTML = `${steps(3)}<div class="page-title"><div><div class="eyebrow">Keep the evidence</div><h1>把这次核查，完整留下。</h1><p data-no-translate>${e(s.question)}</p></div>${isSaved(s) ? badge('met','已保存至你的空间') : badge('neutral','尚未保存')}</div>${context(s)}<div class="notice ${n ? '' : 'info'}"><strong>${n ? `核查尚未完成：${n} 项仍待补充或确认` : '已填写条件完成对照，仍需官方确认'}</strong><p>${e(s.conclusion)} 来源已打开 ${s.opened_sources.length} / ${s.sources.length} 份。</p></div><div class="summary-stats">${Object.keys(statusNames).map(st => `<div class="stat"><strong>${s.checks.filter(c => c.status === st).length}</strong><span>${statusNames[st]}</span></div>`).join('')}</div><section class="panel"><div class="card-caption"><h2>逐项核查记录</h2><small>${date(s.created_at)}</small></div>${checks(s)}</section>${conflict(s)}<section class="panel"><h2>下一步，向谁确认？</h2><p class="panel-description">${s.kind === 'graduation' ? '向所在学院教务老师核对课程完成情况、学分认定和最终毕业资格。' : '向国际交流处核对接收项目、单项语言要求、语言豁免证明、申请窗口与名额。'}</p>${n ? `<ul class="open-list">${unresolved(s).map(c => `<li>${e(c.label)}：${e(c.requirement)}</li>`).join('')}</ul>` : '<p class="hint">带上成绩单及本次核查摘要，确认示例规则是否与你的正式培养方案一致。</p>'}<div class="actions"><button class="primary" data-action="save">${isSaved(s) ? '再次保存核查' : '保存核查记录'} <span aria-hidden="true">↓</span></button><a class="secondary" href="/api/sessions/${s.id}/export" download="policy-review.txt">导出文本</a><button class="secondary" data-action="print">打印 / 保存 PDF</button><a class="text-button" href="#result/${s.id}">← 返回条件与证据</a></div><p class="hint">记录按当前浏览器身份保存。请保留本站 Cookie；清除 Cookie、使用无痕模式或更换设备后无法找回原记录。导出包含背景、证据和未决项。</p></section><div class="print-only"><h2>原文证据与来源</h2>${s.sources.map(src => `<article class="print-source"><h3>${e(src.title)}</h3><p>${e(src.filename)} · ${e(src.issuer)} · 版本 ${e(src.version)} · 生效 ${e(src.effective)}</p><p>适用范围：${e(src.scope)} · ${s.opened_sources.includes(src.id) ? '已打开' : '未打开'} · 示例来源，未经官方认证</p><p class="hint" data-english-only hidden>英文参考译文 · 以中文原文为准</p><p>${e(src.text)}</p><div data-english-only hidden><h3>原文（中文）</h3><p lang="zh-CN" data-no-translate>${e(src.text)}</p></div></article>`).join('')}</div><p class="hint">${e(s.disclaimer)} · 记录编号 ${s.id}</p>`;
}

function saved() {
  main.innerHTML = `<div class="page-title"><div><div class="eyebrow">Your review library</div><h1>留下依据，下次接着核查。</h1><p>${state.saved.length} 份已保存记录 · 仅当前浏览器可见 · 未决问题会随记录一起保留</p></div><a class="primary" href="#home">＋ 新核查</a></div>${state.saved.length ? `<div class="saved-grid">${state.saved.map(s => `<article class="saved-card"><div class="card-caption">${badge(unresolved(s).length ? 'missing' : 'met', unresolved(s).length ? `${unresolved(s).length} 项待确认` : '条件已对照')}<small>${s.kind === 'graduation' ? '毕业要求' : '海外交换'}</small></div><h2 data-no-translate>${e(s.question)}</h2><p>${e(s.profile.intake)} 级 · ${e(s.profile.degree)} · ${e(s.profile.programme)}</p><p>${e(s.conclusion)}</p><span class="hint">${date(s.created_at)} · 来源已打开 ${s.opened_sources.length}/${s.sources.length}</span><div class="actions"><a class="primary" href="#review/${s.id}">打开核查 →</a><a class="text-button" href="/api/sessions/${s.id}/export" download>导出文本 ↓</a></div></article>`).join('')}</div>` : '<section class="empty-state"><span class="example-icon" aria-hidden="true">▤</span><h2>还没有保存的核查</h2><p>从一个问题开始。完成条件核查后，在摘要页保存证据与待办事项。</p><a class="primary" href="#home">开始第一次核查 →</a></section>'}`;
}

function help() {
  main.innerHTML = `<div class="page-title"><div><div class="eyebrow">A guide to your workspace</div><h1>核查有步骤，状态有含义。</h1><p>答案是起点，确认适用范围与原文依据才是关键。</p></div></div><div class="help-grid"><section class="panel"><h2>01 · 提问与确认背景</h2><p>每次选择毕业或交换一个场景。示例卡片只填入问题，不会立即提交。确认学位、专业与入学年份后，补充有关成绩和课程状态。</p><p>对缺失项明确确认后可继续不完整核查；它们不会被判为通过。非标准背景会显示适用性待确认。</p></section><section class="panel"><h2>02 · 理解四种条件状态</h2>${Object.entries({met:'已提供的信息达到本次示例门槛，不等于获得官方资格。',unmet:'已提供的信息未达到适用的示例门槛。',missing:'信息尚未提供，不能作通过或不通过判断。',unresolved:'适用范围、来源差异或其他条件尚需确认。'}).map(([st,text]) => `<p>${badge(st)} ${text}</p>`).join('')}</section><section class="panel"><h2>03 · 检查原文，而不只看答案</h2><p>每项条件下都有带标题的来源按钮。打开后核对文件名、发布单位、版本、生效日期与适用范围。“已打开”表示你看过该来源，不代表完成独立认证。</p><p>交换场景可并排比较原文。接收院校文档较旧也可能规定更严格门槛，不应只依据日期选规则。</p></section><section class="panel"><h2>04 · 保存、修改与导出</h2><p>摘要保存在服务端，可从当前浏览器的“已保存的核查”重开。修改背景会生成新记录；导出包含原文。清除 Cookie 后无法找回之前的记录，请及时导出备份。</p><p>使用 Tab 移动焦点、Enter 激活按钮、Escape 关闭来源面板；状态同时用文字和符号呈现。</p></section></div><div class="notice"><strong>这是教学演示，不是正式资格决定</strong><p>当前仅覆盖两类示例场景，没有接入官方政策库、实时通知或大语言模型。最终资格须向学校确认。记录按匿名浏览器身份隔离，不含注册登录、跨设备同步或账号找回。</p></div>`;
}

function sourceArticle(src, s) {
  return `<article><div class="card-caption">${badge('neutral','示例来源 · 未经官方认证')}${s.opened_sources.includes(src.id) ? badge('met','已打开') : ''}</div><h3>${e(src.title)}</h3><dl class="source-meta">${[['文件名',src.filename],['发布单位',src.issuer],['版本',src.version],['生效日期',src.effective],['适用范围',src.scope],['官方状态','示例文本，未独立核实']].map(([key,value]) => `<div><dt>${key}</dt><dd>${e(value)}</dd></div>`).join('')}</dl><div class="eyebrow">Source passage</div><p class="hint" data-english-only hidden>英文参考译文 · 以中文原文为准</p><blockquote>${e(src.text)}</blockquote><details class="original-source" data-english-only hidden><summary>查看中文原文</summary><blockquote lang="zh-CN" data-no-translate>${e(src.text)}</blockquote></details></article>`;
}

async function showSource(id, compare = false) {
  const s = state.session;
  const sources = compare ? s.sources : s.sources.filter(src => src.id === id);
  if (!sources.length) return;
  dialog.innerHTML = `<div class="dialog-head"><div><h2 id="source-title">${compare ? '并排核对原始要求' : '来源与上下文'}</h2><p>${compare ? '先看适用范围，再看日期。来源差异仍需向国际交流处确认。' : '查看原文，不等于来源已通过官方核实。'}</p></div><div class="dialog-head-actions"><div class="language-switch" role="group" aria-label="界面语言"><button type="button" data-language="zh-CN" lang="zh-CN" data-no-translate>中文</button><button type="button" data-language="en" lang="en" data-no-translate>English</button></div><button class="close-button" data-action="close-source" autofocus>关闭 ×</button></div></div><div class="dialog-body"><div class="${compare ? 'compare-grid' : ''}">${sources.map(src => sourceArticle(src,s)).join('')}</div>${compare ? '<div class="notice"><strong>本次对照采用：单项 ≥ 6.5</strong><p>校级指南要求同时核对接收院校条件；因此用接收院校门槛作临时对照，并保留适用性待确认项。请向国际交流处确认项目规则，不将冲突自动视为已解决。</p></div>' : ''}<p id="source-record-status" class="source-footer" role="status">正在记录本次打开动作…</p></div>`;
  dialog.showModal();
  try {
    let updated = s;
    for (const src of sources) updated = await api(`/api/sessions/${s.id}/open-source`, { source_id: src.id });
    if (state.session?.id === s.id) state.session = updated;
    const index = state.saved.findIndex(r => r.id === s.id);
    if (index >= 0) state.saved[index] = updated;
    if ($('#source-record-status')) $('#source-record-status').textContent = '已记录来源打开状态。请自行核对原文与个人情况，最终资格以学校确认结果为准。';
    if (!dialog.open && state.session?.id === s.id) refreshSessionView(false);
  } catch (err) {
    if ($('#source-record-status')) $('#source-record-status').textContent = `原文已显示，但打开状态保存失败：${err.message}`;
  }
}

async function route() {
  const serial = ++state.route;
  if (dialog.open) dialog.close();
  const [view, id] = (location.hash.slice(1) || 'home').split('/');
  nav(view);
  try {
    if (view === 'home' || !view) home();
    else if (view === 'profile') {
      if (!state.question) { location.hash = 'home'; return; }
      profile();
    } else if (['result','review'].includes(view)) {
      if (state.session?.id !== id) {
        main.innerHTML = '<div class="loading-state" role="status"><div class="spinner"></div>正在读取核查记录…</div>';
        const session = await api(`/api/sessions/${encodeURIComponent(id || '')}`);
        if (serial !== state.route) return;
        state.session = session;
      }
      view === 'result' ? result(state.session) : review(state.session);
    } else if (view === 'saved') {
      main.innerHTML = '<div class="loading-state" role="status">正在读取已保存的核查…</div>';
      const reviews = await api('/api/reviews');
      if (serial !== state.route) return;
      state.saved = reviews;
      $('#saved-count').textContent = reviews.length;
      saved();
    } else if (view === 'help') help();
    else { location.hash = 'home'; return; }
  } catch (err) {
    if (serial !== state.route) return;
    main.innerHTML = `<section class="empty-state"><h1>暂时无法打开这份内容</h1><p role="alert">${e(err.message)}</p><div class="actions"><button class="secondary" data-action="retry">重试</button><a class="primary" href="#home">返回首页</a></div></section>`;
  }
  main.focus({ preventScroll: true });
  window.scrollTo(0,0);
}

document.addEventListener('click', async event => {
  const button = event.target.closest('[data-action]');
  if (!button) return;
  const action = button.dataset.action;
  try {
    if (action === 'example') {
      state.question = (I18n.language === 'en' ? englishExamples : examples)[button.dataset.kind];
      $('#question').value = state.question;
      $('#question').focus();
      toast('已填入示例问题，可修改后开始核查');
    } else if (action === 'edit') {
      state.profile = { ...state.session.profile };
      state.question = state.session.question;
      state.kind = state.session.kind;
      state.editing = true;
      location.hash = 'profile';
    } else if (action === 'cancel-profile') {
      state.profile = profileData($('#profile-form'));
      location.hash = state.editing ? `result/${state.session.id}` : 'home';
    } else if (action === 'source' || action === 'compare') {
      sourceTriggerIndex = Array.from(main.querySelectorAll('[data-action="source"], [data-action="compare"]')).indexOf(button);
      button.disabled = true;
      await showSource(button.dataset.source, action === 'compare');
      button.disabled = false;
    } else if (action === 'close-source') dialog.close();
    else if (action === 'save') {
      button.disabled = true;
      const s = state.session;
      await api(`/api/sessions/${s.id}/save`, {});
      state.saved = await api('/api/reviews');
      $('#saved-count').textContent = state.saved.length;
      if (location.hash === `#review/${s.id}`) review(s);
      toast('核查已保存，可从当前浏览器的“已保存的核查”找回');
    } else if (action === 'print') window.print();
    else if (action === 'retry') await route();
    else if (action === 'reconnect') await init();
  } catch (err) { toast(err.message); button.disabled = false; }
});

document.addEventListener('input', event => {
  if (event.target.id === 'question') state.question = event.target.value;
  if (event.target.closest('#profile-form')) {
    if (event.target.name !== 'acknowledge_missing') $('[name="acknowledge_missing"]').checked = false;
    updateMissing();
  }
});

document.addEventListener('submit', async event => {
  if (event.target.id === 'question-form') {
    event.preventDefault();
    const q = $('#question').value.trim();
    const graduation = /毕业|学分|graduat|credit/i.test(q);
    const exchange = /交换|交流|exchange|ielts|雅思/i.test(q);
    if (q.length < 2 || graduation === exchange) {
      $('#question-error').textContent = '请一次询问一个场景：毕业学分要求，或海外交换资格。其他政策尚未接入。';
      $('#question').focus();
      return;
    }
    state.question = q;
    state.kind = graduation ? 'graduation' : 'exchange';
    state.editing = false;
    location.hash = 'profile';
  } else if (event.target.id === 'profile-form') {
    event.preventDefault();
    const form = event.target;
    const button = $('[type="submit"]', form);
    const currentRoute = state.route;
    const p = profileData(form);
    state.profile = p;
    button.disabled = true;
    button.textContent = '正在对照示例条件…';
    $('#profile-error').textContent = '';
    try {
      const session = await api('/api/evaluate', { question: state.question, profile: p, acknowledge_missing: $('[name="acknowledge_missing"]',form).checked });
      if (currentRoute !== state.route) return;
      state.session = session;
      location.hash = `result/${session.id}`;
    } catch (err) {
      if (currentRoute !== state.route) return;
      $('#profile-error').textContent = err.message;
      button.disabled = false;
      button.textContent = '确认背景并核查 →';
    }
  }
});

function refreshSessionView(restoreFocus = true) {
  const s = state.session;
  if (!s) return;
  const expanded = Array.from(main.querySelectorAll('details')).map(detail => detail.open);
  if (location.hash === `#result/${s.id}`) result(s);
  else if (location.hash === `#review/${s.id}`) review(s);
  else return;
  main.querySelectorAll('details').forEach((detail, index) => { detail.open = expanded[index] || false; });
  if (restoreFocus) main.querySelectorAll('[data-action="source"], [data-action="compare"]')[sourceTriggerIndex]?.focus({ preventScroll: true });
}
dialog.addEventListener('close', () => refreshSessionView());
window.addEventListener('hashchange', route);

async function init() {
  try {
    await I18n.ready;
    const bootstrap = await api('/api/bootstrap');
    state.token = bootstrap.token;
    state.saved = await api('/api/reviews');
    $('#saved-count').textContent = state.saved.length;
    await route();
  } catch (err) {
    main.innerHTML = `<section class="empty-state"><h1>无法连接服务</h1><p role="alert">${e(err.message)}</p><p>请检查网络连接，稍后重试；本地运行时请确认服务已经启动。</p><button class="primary" data-action="reconnect">重新连接</button></section>`;
  }
}
init();
