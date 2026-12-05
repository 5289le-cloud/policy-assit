'use strict';

const $ = (selector, root = document) => root.querySelector(selector);
const main = $('#main');
const dialog = $('#source-dialog');
let sourceTriggerIndex = -1;
const state = { token: '', saved: [], session: null, question: '', kind: 'graduation', profile: null, editing: false, route: 0 };
const statusNames = { met: '满足', unmet: '不满足', missing: '未提供', unresolved: '待确认' };
const statusIcons = { met: '✓', unmet: '×', missing: '!', unresolved: '·' };
const examples = { graduation: '我是2024级计算机科学硕士，已获批准30学分，研究方法必修课已通过，毕业项目尚未确认。我满足毕业要求吗？', exchange: '我是2024级计算机科学硕士，GPA为3.4（4分制），雅思总分7，听力7、阅读7、口语6.5，写作成绩未提供。我能申请欧洲示例交换项目吗？' };
const englishExamples = { graduation: 'I am a 2024 MSc Computer Science student with 30 approved credits. I passed research methods; my graduation project is unconfirmed. Can I graduate?', exchange: 'I am a 2024 MSc Computer Science student. My GPA is 3.4/4 and IELTS is 7 overall, listening 7, reading 7, speaking 6.5; writing is not provided. Can I apply for the sample European exchange?' };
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
  return `<ol class="steps" aria-label="核查流程">${['提出问题', '确认背景', '核对条件与证据', '保存核查'].map((label, i) => `<li class="${i === current ? 'current' : i < current ? 'completed' : ''}" ${i === current ? 'aria-current="step"' : ''}>${label}</li>`).join('')}</ol>`;
}

function home() {
  main.innerHTML = `<section class="hero"><div class="hero-copy"><div class="eyebrow">POLICY-ASSIST / YOUR NEXT STEP</div><div class="hero-heading"><h1>把复杂的政策，<br><em>变成清晰的下一步。</em></h1><p>带上你的问题与文章，<br>我们一起找依据、核条件、留记录。</p></div><div class="hero-meta"><span>原文可追溯</span><span>每一步有依据</span></div></div><aside class="journey-map" aria-label="核查路线"><div class="journey-caption"><span class="journey-dot"></span><span>一份清晰的核查，从这里开始</span><span aria-hidden="true">↗</span></div><div class="journey-stops"><div><b aria-hidden="true">01</b><span>提出问题<small>选好你的核查依据</small></span><i aria-hidden="true">✦</i></div><div><b aria-hidden="true">02</b><span>确认背景<small>让条件与你相关</small></span></div><div><b aria-hidden="true">03</b><span>核对原文<small>把每个判断讲清楚</small></span></div><div><b aria-hidden="true">04</b><span>留下记录<small>下次从这里继续</small></span><i aria-hidden="true">⚑</i></div></div><span class="journey-decoration" aria-hidden="true">✳</span></aside></section>
    <form id="question-form" class="question-card"><div class="card-caption start-caption"><div><span class="small-label">LET’S BEGIN</span><h2><label for="question">这次，你想核查什么？</label></h2></div><span class="start-badge">第一步 · 提出问题</span></div><label class="visually-hidden" for="review-source">核查依据</label><select class="visually-hidden" id="review-source" name="source" tabindex="-1"><option value="sample">示例政策</option><option value="document">我自己的文章</option></select><div class="source-choices" role="group" aria-label="核查依据"><button type="button" data-source-choice="sample" aria-pressed="true"><span class="choice-icon" aria-hidden="true">▤</span><span><strong>示例政策</strong><small>从毕业或交换问题开始</small></span><span class="choice-indicator" aria-hidden="true"></span></button><button type="button" data-source-choice="document" aria-pressed="false"><span class="choice-icon" aria-hidden="true">↥</span><span><strong>我自己的文章</strong><small>上传文件，核查你的问题</small></span><span class="choice-indicator" aria-hidden="true"></span></button></div><div id="article-source-fields" hidden><div class="field upload-zone"><span class="upload-heading"><span aria-hidden="true">↥</span> 选择你的文章</span><span class="hint">PDF / DOCX / TXT</span><input id="review-file" type="file" accept=".pdf,.docx,.txt" hidden><div class="file-picker"><button id="choose-review-file" type="button" aria-describedby="review-file-name">选择文件</button><span id="review-file-name" class="hint" aria-live="polite">未选择文件</span></div></div><label class="field">或使用已上传文章<select id="review-document"><option value="">正在读取文章…</option></select></label><p class="hint">PDF、DOCX、TXT；最多 5 MB、40 页 PDF、15 万字符。扫描件需先 OCR。最多 10 篇文章。</p><p class="hint">选择文件后，点击下方“开始核查”即可继续，无需单独上传。</p><button id="remove-review-document" type="button" class="text-button">删除所选文章</button></div><label class="question-label" for="question">写下你的具体问题</label><textarea id="question" name="question" minlength="2" maxlength="300" required placeholder="例如：我的毕业学分够了，是否还需要完成必修课和毕业项目？" aria-describedby="question-hint">${e(state.question)}</textarea><div id="question-error" class="error" role="alert"></div><div class="question-bottom"><span id="question-hint" class="hint">当前支持：毕业学分 · 海外交换资格<br>以下为教学示例，不连接学校官方政策库。</span><button class="primary" type="submit">开始核查 <span aria-hidden="true">↗</span></button></div></form>
    <div class="section-heading"><h2>也可以从这些问题开始</h2><span>示例含虚构背景；可勾选 AI 辅助提取并核对</span></div><div class="example-grid"><button class="example" data-action="example" data-kind="graduation"><span class="example-icon" aria-hidden="true">▱</span><span class="overline">GRADUATION</span><h3>我的毕业要求，都满足了吗？</h3><p>AI 可提取问题中的学分与课程信息，辅助对照毕业原文。</p><span class="example-action">使用毕业核查示例 <span aria-hidden="true">↗</span></span></button><button class="example" data-action="example" data-kind="exchange"><span class="example-icon" aria-hidden="true">↗</span><span class="overline">OVERSEAS EXCHANGE</span><h3>我可以申请这个交换项目吗？</h3><p>AI 可提取 GPA 与雅思成绩，辅助解释不同来源的要求。</p><span class="example-action">使用交换核查示例 <span aria-hidden="true">↗</span></span></button></div>
    <div class="process-strip">${[['01', '先确认，适用于谁', '专业、学位和入学年份决定政策范围。'], ['02', '看条件，也看出处', '原文、版本、发布单位一起核对。'], ['03', '把待办，一起留下', '保存证据和仍需向学院确认的问题。']].map(([n, t, p]) => `<div class="process-step"><span class="process-number">${n}</span><div><h3>${t}</h3><p>${p}</p></div></div>`).join('')}</div>`;
  setupReviewSource();

}

function selectField(name, label, options, value, hint = '') {
  return `<label class="field">${e(label)}<select name="${name}" required>${value === '' ? '<option value="" selected>未提供，请补充</option>' : ''}${options.map(([v, t]) => `<option value="${e(v)}" ${String(value) === String(v) ? 'selected' : ''}>${e(t)}</option>`).join('')}</select>${hint ? `<small>${hint}</small>` : ''}</label>`;
}

function numberField(name, label, value, min, max, step = '.5') {
  return `<label class="field">${e(label)}<input name="${name}" type="number" min="${min}" max="${max}" step="${step}" value="${e(value)}" placeholder="未提供" inputmode="decimal" ${name === 'intake' ? 'required' : ''}><small>${min}–${max}${name === 'gpa' ? '（4.0 制）' : ''}</small></label>`;
}

function profile() {
  const p = state.profile || { ...defaultProfile };
  main.innerHTML = `${steps(1)}<div class="page-title"><div><h1>${state.editing ? '更新背景，重新核查。' : '先确认，这份政策适用于你。'}</h1><p>${state.sampleAnswer ? 'AI 已从问题中提取背景。请核对预填内容，只需补充尚未提供的信息。' : '以下示例信息可修改。请确认后再继续，背景不同，适用条件也可能不同。'}</p></div></div>${state.sampleAnswer ? renderExtractedBackground(state.sampleAnswer) + renderAIAnswer(state.sampleAnswer) : ''}<div class="two-column"><form id="profile-form" class="panel"><fieldset class="form-section"><legend>学生基本信息</legend><div class="field-grid">${selectField('degree', '学位类型', [['硕士','硕士'],['本科','本科'],['其他','其他 / 联合培养']], p.degree)}${selectField('programme', '所属专业', [['计算机科学','计算机科学'],['其他专业','其他专业']], p.programme)}${numberField('intake', '入学年份', p.intake, 2000, 2100, 1)}</div></fieldset>
    ${state.kind === 'graduation' ? `<fieldset class="form-section"><legend>毕业条件</legend><div class="field-grid">${numberField('credits', '已获批准的学分', p.credits, 0, 300, '.5')}${selectField('required_course', '研究方法必修课', [['unknown','尚未确认'],['yes','已完成并通过'],['no','未完成']], p.required_course)}${selectField('project', '毕业项目', [['unknown','尚未确认'],['yes','已完成并通过'],['no','未完成']], p.project)}</div></fieldset>` : `<fieldset class="form-section"><legend>交换申请条件</legend><div class="field-grid">${numberField('gpa', '平均绩点 GPA', p.gpa, 0, 4, '.01')}</div></fieldset><fieldset class="form-section"><legend>语言要求</legend><label class="check-label"><input type="checkbox" name="language_exempt" ${p.language_exempt ? 'checked' : ''}><span>语言要求不适用 / 申请语言豁免<small class="hint">（仍需接收院校书面确认）</small></span></label><div id="language-fields" class="field-grid" ${p.language_exempt ? 'hidden' : ''}>${[['overall','雅思总分'],['listening','听力'],['reading','阅读'],['speaking','口语'],['writing','写作']].map(([key,label]) => numberField(key,label,p[key],0,9)).join('')}</div><p class="hint">单项要求可能高于校级指南，请以适用项目的正式要求为依据。</p></fieldset>`}
    <div id="missing-notice" class="notice" hidden><strong>还有信息未提供</strong><p id="missing-fields"></p><label class="check-label"><input type="checkbox" name="acknowledge_missing"><span>我已确认上述缺失项，继续进行不完整核查。缺失信息不会被视为满足条件。</span></label></div><div id="profile-error" class="error" role="alert"></div><div class="actions spread"><button type="button" class="text-button" data-action="cancel-profile">← ${state.editing ? '返回原核查' : '修改问题'}</button><button type="submit" class="primary">确认背景并核查 <span aria-hidden="true">→</span></button></div></form><aside class="aside-card"><div class="eyebrow">Your question</div><p class="question-quote" data-no-translate>${e(state.question)}</p><hr><h2>为什么需要这些信息？</h2><p>相同的问题，可能因学位、专业、入学年份或申请项目而得到不同结论。</p><ul><li>当前毕业示例覆盖 2024–2026 级计算机科学硕士。</li><li>交换示例覆盖 2024–2026 级本科和硕士，项目适用性仍需核实。</li><li>超出范围时保留未决状态，不推断你不符合资格。</li></ul><p>资料与核查记录按当前浏览器身份隔离。仅在勾选 AI 辅助时，将问题（含其中的背景）与核查依据发送给 AI 服务。</p>${state.editing ? '<div class="notice info">重新核查会创建新记录，原有已保存记录不会被覆盖。</div>' : ''}</aside></div>`;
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
  return `<button type="button" class="source-button ${opened ? 'opened' : ''}" data-action="source" data-source="${e(src.id)}" aria-label="打开原文：${e(src.title)}${opened ? '，已打开' : ''}"><span aria-hidden="true">▤</span> ${e(src.title)}${opened ? ' · 已打开' : ''}</button>`;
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
  if (s.kind === 'document') return documentReview(s, false);
  main.innerHTML = `${steps(2)}<div class="page-title"><div><div class="eyebrow">Your policy check</div><h1>条件，一条一条核对。</h1><p data-no-translate>${e(s.question)}</p></div><a class="text-button" href="#home">开始新核查 ↗</a></div>${s.ai_answer ? renderAIAnswer(s.ai_answer) : ''}${context(s)}<div class="two-column"><div><section class="panel answer-panel">${badge('neutral','临时核查结果')}${isSaved(s) ? ' ' + badge('met','已保存') : ''}<h2>${e(s.conclusion)}</h2><p class="hint">生成于 ${date(s.created_at)} · ${s.sources.length} 份示例来源 · 未进行官方认证</p><div class="notice info">已完成问题与背景匹配。接下来请逐条核对条件，并打开来源检查原文。</div><div class="status-legend">${Object.keys(statusNames).map(st => badge(st)).join('')}</div>${checks(s)}</section>${conflict(s)}${exceptions(s)}</div>${verification(s)}</div>`;
}

function review(s) {
  if (s.kind === 'document') return documentReview(s, true);
  const n = unresolved(s).length;
  main.innerHTML = `${steps(3)}<div class="page-title"><div><div class="eyebrow">Keep the evidence</div><h1>把这次核查，完整留下。</h1><p data-no-translate>${e(s.question)}</p></div>${isSaved(s) ? badge('met','已保存至你的空间') : badge('neutral','尚未保存')}</div>${s.ai_answer ? renderAIAnswer(s.ai_answer) : ''}${context(s)}<div class="notice ${n ? '' : 'info'}"><strong>${n ? `核查尚未完成：${n} 项仍待补充或确认` : '已填写条件完成对照，仍需官方确认'}</strong><p>${e(s.conclusion)} 来源已打开 ${s.opened_sources.length} / ${s.sources.length} 份。</p></div><div class="summary-stats">${Object.keys(statusNames).map(st => `<div class="stat"><strong>${s.checks.filter(c => c.status === st).length}</strong><span>${statusNames[st]}</span></div>`).join('')}</div><section class="panel"><div class="card-caption"><h2>逐项核查记录</h2><small>${date(s.created_at)}</small></div>${checks(s)}</section>${conflict(s)}<section class="panel"><h2>下一步，向谁确认？</h2><p class="panel-description">${s.kind === 'graduation' ? '向所在学院教务老师核对课程完成情况、学分认定和最终毕业资格。' : '向国际交流处核对接收项目、单项语言要求、语言豁免证明、申请窗口与名额。'}</p>${n ? `<ul class="open-list">${unresolved(s).map(c => `<li>${e(c.label)}：${e(c.requirement)}</li>`).join('')}</ul>` : '<p class="hint">带上成绩单及本次核查摘要，确认示例规则是否与你的正式培养方案一致。</p>'}<div class="actions"><button class="primary" data-action="save">${isSaved(s) ? '再次保存核查' : '保存核查记录'} <span aria-hidden="true">↓</span></button><a class="secondary" href="/api/sessions/${s.id}/export" download="policy-review.txt">导出文本</a><button class="secondary" data-action="print">打印 / 保存 PDF</button><a class="text-button" href="#result/${s.id}">← 返回条件与证据</a></div><p class="hint">记录按当前浏览器身份保存。请保留本站 Cookie；清除 Cookie、使用无痕模式或更换设备后无法找回原记录。导出包含背景、证据和未决项。</p></section><div class="print-only"><h2>原文证据与来源</h2>${s.sources.map(src => `<article class="print-source"><h3>${e(src.title)}</h3><p>${e(src.filename)} · ${e(src.issuer)} · 版本 ${e(src.version)} · 生效 ${e(src.effective)}</p><p>适用范围：${e(src.scope)} · ${s.opened_sources.includes(src.id) ? '已打开' : '未打开'} · 示例来源，未经官方认证</p><p class="hint" data-english-only hidden>英文参考译文 · 以中文原文为准</p><p>${e(src.text)}</p><div data-english-only hidden><h3>原文（中文）</h3><p lang="zh-CN" data-no-translate>${e(src.text)}</p></div></article>`).join('')}</div><p class="hint">${e(s.disclaimer)} · 记录编号 ${s.id}</p>`;
}

function saved() {
  main.innerHTML = `<div class="page-title"><div><div class="eyebrow">Your review library</div><h1>留下依据，下次接着核查。</h1><p>${state.saved.length} 份已保存记录 · 仅当前浏览器可见 · 未决问题会随记录一起保留</p></div><a class="primary" href="#home">＋ 新核查</a></div>${state.saved.length ? `<div class="saved-grid">${state.saved.map(s => `<article class="saved-card"><div class="card-caption">${badge(unresolved(s).length ? 'missing' : 'met', unresolved(s).length ? `${unresolved(s).length} 项待确认` : '条件已对照')}<small>${s.kind === 'document' ? '上传文章核查' : s.kind === 'graduation' ? '毕业要求' : '海外交换'}</small></div><h2 data-no-translate>${e(s.question)}</h2><p data-no-translate>${s.kind === 'document' ? e(s.profile.background) : `${e(s.profile.intake)} 级 · ${e(s.profile.degree)} · ${e(s.profile.programme)}`}</p><p>${e(s.conclusion)}</p><span class="hint">${date(s.created_at)} · 来源已打开 ${s.opened_sources.length}/${s.sources.length}</span><div class="actions"><a class="primary" href="#review/${s.id}">打开核查 →</a><a class="text-button" href="/api/sessions/${s.id}/export" download>导出文本 ↓</a></div></article>`).join('')}</div>` : '<section class="empty-state"><span class="example-icon" aria-hidden="true">▤</span><h2>还没有保存的核查</h2><p>从一个问题开始。完成条件核查后，在摘要页保存证据与待办事项。</p><a class="primary" href="#home">开始第一次核查 →</a></section>'}`;
}

function help() {
  main.innerHTML = `<div class="page-title"><div><div class="eyebrow">A guide to your workspace</div><h1>核查有步骤，状态有含义。</h1><p>答案是起点，确认适用范围与原文依据才是关键。</p></div></div><div class="help-grid"><section class="panel"><h2>01 · 提问与确认背景</h2><p>示例入口使用毕业或交换政策的固定规则；文章入口可上传自己的材料。开启 AI 后，会理解问题、引用原文并提取背景，核对预填内容即可继续。</p><p>文章 AI 流程无需手选原文。确认背景后，AI 会再结合背景与引用，逐项填写条件、初步判断和理由。缺失信息不会自动视为满足。</p></section><section class="panel"><h2>02 · 理解四种条件状态</h2>${Object.entries({met:'已提供的信息达到本次示例门槛，不等于获得官方资格。',unmet:'已提供的信息未达到适用的示例门槛。',missing:'信息尚未提供，不能作通过或不通过判断。',unresolved:'适用范围、来源差异或其他条件尚需确认。'}).map(([st,text]) => `<p>${badge(st)} ${text}</p>`).join('')}</section><section class="panel"><h2>03 · 核对条件并确认判断</h2><p>文章 AI 卡片提供「确认此项判断」和「确认全部判断」，原文可展开查看。修改卡片取消该项确认，修改背景取消全部确认；未确认项也可生成摘要。</p><p>确认表示你认可当前判断，不等于满足条件或获得正式资格。适用范围另行记录；示例规则和手动文章核查保留各自的来源核对流程。</p></section><section class="panel"><h2>04 · 保存、修改与导出</h2><p>摘要保存在服务端，可从当前浏览器的“已保存的核查”重开。修改背景会生成新记录；导出包含原文。清除 Cookie 后无法找回之前的记录，请及时导出备份。</p><p>使用 Tab 移动焦点、Enter 激活按钮、Escape 关闭来源面板；状态同时用文字和符号呈现。</p></section></div><div class="notice"><strong>这是教学演示，不是正式资格决定</strong><p>支持两类示例规则和自有文章的 AI 辅助核查，未接入官方政策库或实时通知。AI 问答发送问题与原文，逐项核查还发送确认后的背景。记录按匿名浏览器身份隔离，没有账号找回。</p></div>`;
}

function sourceArticle(src, s) {
  if (s.kind === 'document') return `<article><span>用户上传 · 未核实</span><h3 data-no-translate>${e(src.title)}</h3><p>请核对发布单位、版本、生效日期、适用范围与例外。</p><blockquote data-no-translate class="document-excerpt">${e(src.text)}</blockquote></article>`;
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
      if (state.sourceMode === 'document' && state.documentEvidence) documentEvidence(state.documentEvidence, state.documentDraft.docId);
      else profile();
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
    } else if (view === 'documents') { state.sourceMode = 'document'; location.hash = 'home'; return; }
    else if (view === 'help') help();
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
      $('#review-source').value = 'sample';
      $('#review-source').dispatchEvent(new Event('change'));
      state.question = (I18n.language === 'en' ? englishExamples : examples)[button.dataset.kind];
      $('#question').value = state.question;
      $('#question').focus();
      toast('已填入示例问题，可修改后开始核查');
    } else if (action === 'edit') {
      state.sampleAnswer = state.session.ai_answer || null;
      state.sourceMode = state.session.kind === 'document' ? 'document' : 'sample';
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
    if ($('#review-source').value === 'document') {
      await beginArticleReview(q);
      return;
    }
    state.sourceMode = 'sample';
    state.documentDraft = null;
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
    state.sampleAnswer = null;
    if ($('#use-ai-answer')?.checked) {
      const button = $('#question-form [type=submit]');
      const serial = state.route;
      button.disabled = true;
      button.textContent = 'AI 正在理解问题并阅读文稿…';
      try {
        const answer = await api('/api/ai/sample', {question:q,kind:state.kind,consent:true,language:I18n.language});
        if (serial !== state.route) return;
        state.sampleAnswer = answer;
        state.profile = {...emptyProfile(), ...answer.extracted_profile};
      } catch (err) {
        if (serial === state.route) $('#question-error').textContent = err.message;
        return;
      } finally { button.disabled = false; button.textContent = '开始核查'; }
    }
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
      const session = await api('/api/evaluate', { question: state.question, profile: p, answer_id: state.sampleAnswer?.id, acknowledge_missing: $('[name="acknowledge_missing"]',form).checked });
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
  if (s.kind === 'document' && $('#document-check-form')) return;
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
    state.ai = bootstrap.ai || {enabled:false};
    state.saved = await api('/api/reviews');
    $('#saved-count').textContent = state.saved.length;
    await route();
  } catch (err) {
    main.innerHTML = `<section class="empty-state"><h1>无法连接服务</h1><p role="alert">${e(err.message)}</p><p>请检查网络连接，稍后重试；本地运行时请确认服务已经启动。</p><button class="primary" data-action="reconnect">重新连接</button></section>`;
  }
}
init();


function setupReviewSource() {
  const serial = state.route;
  if (state.ai?.enabled) {
    const answerOption = document.createElement('div');
    answerOption.className = 'notice info';
    answerOption.innerHTML = `<label class="check-label"><input id="use-ai-answer" type="checkbox"><span>使用 AI 提取背景并依据原文回答</span></label><p class="hint"><span>勾选表示同意将问题（含其中的个人背景）与文章或示例政策发送给 AI 服务；长文最多分析 24,000 字符。</span> <span data-no-translate>${e(state.ai.provider)}</span></p>`;
    $('#question').insertAdjacentElement('afterend', answerOption);
  }
  const selector = $('#review-source');
  selector.value = state.sourceMode || 'sample';
  const update = () => {
    state.sourceMode = selector.value;
    document.querySelectorAll('[data-source-choice]').forEach(el => el.setAttribute('aria-pressed', String(el.dataset.sourceChoice === selector.value)));
    $('#article-source-fields').hidden = selector.value !== 'document';
    $('#question-hint').textContent = selector.value === 'document' ? '以你的文章为依据，继续确认背景与核对条件。' : '当前支持：毕业学分 · 海外交换资格';
    $('#question').placeholder = selector.value === 'document' ? '例如：根据这份文件，我是否符合申请条件？' : '例如：我的毕业学分够了，是否还需要完成必修课和毕业项目？';
  };
  selector.onchange = update;
  document.querySelectorAll('[data-source-choice]').forEach(el => el.onclick = () => { if (selector.disabled) return; selector.value = el.dataset.sourceChoice; update(); });
  update();
  const updateFileName = () => {
    const file = $('#review-file').files[0];
    const label = $('#review-file-name');
    label.toggleAttribute('data-no-translate', Boolean(file));
    label.textContent = file ? file.name : '未选择文件';
    I18n.apply();
  };
  $('#choose-review-file').onclick = () => $('#review-file').click();
  $('#review-file').onchange = () => { $('#review-document').value = ''; updateFileName(); };
  $('#review-document').onchange = () => { $('#review-file').value = ''; state.selectedDocument = $('#review-document').value; updateFileName(); };
  api('/api/documents').then(docs => {
    if (serial !== state.route || !$('#review-document')) return;
    $('#review-document').innerHTML = '<option value="">请选择文章</option>' + docs.map(d=>`<option data-no-translate value="${e(d.id)}">${e(d.name)}</option>`).join('');
    $('#review-document').value = state.selectedDocument || '';
  }).catch(err => { if (serial === state.route && $('#question-error')) $('#question-error').textContent = err.message; });
  $('#remove-review-document').onclick = async () => {
    const id = $('#review-document').value;
    if (!id || !confirm(I18n.language === 'en' ? 'Delete this uploaded article? Saved review snapshots are kept.' : '删除这篇上传文章？已保存核查中的快照仍会保留。')) return;
    try {
      const response = await fetch(`/api/documents/${encodeURIComponent(id)}`, {method:'DELETE',headers:{'X-CSRF-Token':state.token}});
      const result = await response.json();
      if (!response.ok) throw new Error(result.error);
      state.selectedDocument = '';
      if (serial === state.route) { $('#review-document').selectedOptions[0]?.remove(); $('#review-document').value = ''; }
    } catch (err) { if (serial === state.route) $('#question-error').textContent = err.message; }
  };
}

async function beginArticleReview(question) {
  const serial = state.route;
  const button = $('#question-form [type=submit]');
  const useAI = $('#use-ai-answer')?.checked === true;
  const file = $('#review-file').files[0];
  let id = $('#review-document').value;
  button.disabled = true;
  $('#question-error').textContent = '';
  const source = $('#review-source');
  source.disabled = true;
  try {
    if (!file && !id) throw new Error('请上传文章或选择已上传文章');
    if (file) {
      if (file.size > 5 * 1024 * 1024) throw new Error('请选择不超过 5 MB 的文件');
      button.textContent = '正在处理，请稍候…';
      const payload = new FormData(); payload.append('file', file);
      const response = await fetch('/api/documents', {method:'POST',headers:{'X-CSRF-Token':state.token},body:payload});
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || '上传失败');
      id = result.id;
    }
    state.selectedDocument = id;
    const evidence = await api(`/api/documents/${encodeURIComponent(id)}/search`, {question});
    if (useAI) {
      button.textContent = 'AI 正在理解问题并阅读文稿…';
      try {
        evidence.ai_answer = await api(`/api/documents/${encodeURIComponent(id)}/ai-answer`, {question,consent:true,language:I18n.language});
        // Prefer the answer's real cited passages over keyword-only matches.
        evidence.matches = evidence.ai_answer.sources;
      } catch (err) { throw err; }
    }
    if (serial !== state.route) return;
    state.question = question;
    state.documentDraft = {docId:id, question};
    state.documentEvidence = evidence;
    location.hash = 'profile';
  } catch (err) { if (serial === state.route) $('#question-error').textContent = err.message; }
  finally { button.disabled = false; source.disabled = false; button.textContent = '开始核查'; }
}

function documentEvidence(result, docId) {
  state.documentDraft = {docId, question: result.question, answerId: result.ai_answer?.id};
  if (result.ai_answer) {
    state.documentDraft.automaticEvidence = true;
    main.innerHTML = `${steps(1)}<div class="page-title"><div><h1>确认背景与核查依据</h1><p data-no-translate>${e(result.question)}</p></div><a class="text-button" href="#home">修改问题与核查依据</a></div><p class="notice info">AI 已根据问题查找引用原文，无需选择段落。可展开引用查看依据。</p>${renderExtractedBackground(result.ai_answer)}${renderAIAnswer(result.ai_answer)}`;
    if (result.ai_answer.sources.length) {
      main.innerHTML += `<form id="document-background" class="panel"><h2>确认个人背景</h2><label class="field">问题中提供的信息（可修改或补充）<textarea name="background" maxlength="3000" required>${e(result.ai_answer.user_facts?.length ? result.ai_answer.user_facts.join('\n') : result.question)}</textarea></label><p class="hint">继续后，AI 将使用你确认的背景和已找到的原文，逐项填写条件、初步判断与理由。你可以修改并确认。</p><button type="submit" class="primary">确认背景并让 AI 逐项核查</button><p role="alert"></p></form>`;
    } else {
      main.innerHTML += '<p class="notice">AI 未找到可引用的依据，请补充文稿或修改问题。不会将无依据的回答当作核查结果。</p><a class="primary" href="#home">返回修改问题或文章</a>';
    }
    return;
  }
  main.innerHTML = `${steps(1)}<div class="page-title"><div><h1>确认背景与核查依据</h1><p data-no-translate>${e(result.question)}</p></div><a class="text-button" href="#home">修改问题与核查依据</a></div><p>${result.matches.length ? '请选择相关原文，并核对从问题中带入的背景，无需重复输入。' : '未找到匹配原文，可浏览全文选择依据，或返回修改问题。'}</p><button type="button" class="secondary" id="browse-review-evidence">浏览全文选择依据</button>` + result.matches.map(p => `<article class="panel"><label class="check-label"><input type="checkbox" name="passages" value="${p.index}" form="document-background"><span>选为核查依据</span></label><h2 data-no-translate>${e(result.name)} · ${p.kind === 'page' ? 'Page' : 'Paragraph'} ${p.number}</h2><blockquote data-no-translate class="document-excerpt">${e(p.text)}</blockquote></article>`).join('') + (result.matches.length ? `<form id="document-background" class="panel"><h2>确认个人背景</h2><p>选择 1–10 段相关原文。片段可能包含多个条件，请结合全文核对例外与遗漏。</p><label class="field">问题中提供的信息（可修改或补充）<textarea name="background" maxlength="3000" required placeholder="可补充尚未提供的信息">${e(result.ai_answer?.user_facts?.length ? result.ai_answer.user_facts.join("\n") : result.question)}</textarea></label><button type="submit" class="primary">确认背景并逐项核查</button><p role="alert"></p></form>` : '');
  if (result.ai_answer) {
    main.querySelector('.page-title').insertAdjacentHTML('afterend', renderExtractedBackground(result.ai_answer) + renderAIAnswer(result.ai_answer));
    main.querySelectorAll('[name=passages]').forEach((el,i)=>el.checked=i<10);
  }
  if (result.ai_error) main.querySelector('.page-title').insertAdjacentHTML('afterend', `<p class="notice" role="status">${e(result.ai_error)} <span>仍可浏览原文并继续手动核查。</span></p>`);
  setupAIDraft(result, docId);
  const serial = state.route;
  $('#browse-review-evidence').onclick = async () => {
    const background = $('#document-background textarea')?.value || '';
    const checked = [...main.querySelectorAll('[name=passages]:checked')].map(el=>el.value);
    try {
      const doc = await api(`/api/documents/${encodeURIComponent(docId)}`);
      if (serial !== state.route) return;
      documentEvidence({...result,name:doc.name,question:result.question,matches:doc.passages.map((p,index)=>({...p,index}))}, docId);
      if ($('#document-background textarea')) $('#document-background textarea').value = background;
      main.querySelectorAll('[name=passages]').forEach(el=>el.checked=checked.includes(el.value));
    } catch (err) { if (serial === state.route) toast(err.message); }
  };
}

function emptyProfile() {
  return {degree:'',programme:'',intake:null,credits:null,required_course:'unknown',project:'unknown',gpa:null,overall:null,listening:null,reading:null,speaking:null,writing:null,language_exempt:false};
}

function renderExtractedBackground(answer) {
  const quotes = [...new Set([...(answer.user_facts || []), ...Object.values(answer.profile_evidence || {})])];
  return `<section class="panel"><h2>AI 从问题中提取的背景</h2>${answer.background_needs_review ? '<p class="notice">部分背景未能可靠对应原问题，未自动填入；请核对或补充。原文回答仍可继续查看。</p>' : ''}${quotes.length ? `<p>以下信息来自你的问题，已预填；请核对后继续。</p><ul>${quotes.map(q=>`<li data-no-translate>${e(q)}${answer.user_fact_evidence?.[q] && answer.user_fact_evidence[q] !== q ? `<blockquote>${e(answer.user_fact_evidence[q])}</blockquote>` : ''}</li>`).join('')}</ul>` : '<p>问题中没有明确的个人背景。已保留原问题；未提供的信息不会被视为满足条件。</p>'}</section>`;
}

function renderAIAnswer(answer) {
  return `<section class="panel ai-answer"><div class="small-label">AI · DOCUMENT Q&amp;A</div><h2>根据文稿回答你的问题</h2><p class="hint">AI 回答需核对原文，不代表正式资格判定。</p><h3>问题理解</h3><p data-no-translate>${e(answer.interpretation)}</p>${answer.partial_document ? '<p class="notice">本次仅分析部分文稿，未引用的内容仍可能包含相关条件或例外。</p>' : '<p class="hint">本次已将全部提取文字提供给 AI；仍可能存在遗漏或理解错误。</p>'}${answer.status === 'insufficient' ? '<p class="notice">现有材料不足以完整回答，以下列出可确认内容与待补充信息。</p>' : ''}${answer.claims.map(c=>`<article class="ai-answer-point"><p data-no-translate>${e(c.text)}</p>${c.source_indices.map(i=>{const source=answer.sources.find(p=>p.index===i);return `<details><summary><span>查看引用原文</span> · <span data-no-translate>${source.kind === 'page' ? 'Page' : 'Paragraph'} ${source.number}</span></summary><blockquote data-no-translate>${e(source.text)}</blockquote></details>`;}).join('')}</article>`).join('')}${answer.missing_information.length ? `<h3>仍需补充或确认</h3><ul>${answer.missing_information.map(t=>`<li data-no-translate>${e(t)}</li>`).join('')}</ul>` : ''}<p class="hint">请核对提取的背景与引用原文，再继续逐项核查；回答随核查记录保存。</p></section>`;
}

function setupAIDraft(result, docId) {
  const form = $('#document-background');
  if (!form) return;
  const section = document.createElement('section');
  section.className = 'ai-panel';
  section.innerHTML = `<h3>AI 辅助整理条件</h3><p class="hint">先选择原文。AI 仅分析所选片段，可能遗漏条件；请核对全文和例外。</p>${state.ai?.enabled ? `<p class="hint"><span>AI 服务：</span><span data-no-translate>${e(state.ai.provider)}</span></p><label class="check-label"><input type="checkbox" id="ai-consent"><span>我同意将问题和所选原文发送给 AI 服务；本次不发送个人背景。</span></label><button type="button" class="secondary" id="generate-ai">整理所选原文中的条件</button>` : '<p class="hint">AI 尚未配置，仍可继续手动核查。</p>'}<p id="ai-feedback" role="status"></p><div id="ai-conditions"></div>`;
  form.insertBefore(section, form.querySelector('[type=submit]'));
  const reset = () => { state.documentDraft.ai = null; $('#ai-conditions').replaceChildren(); };
  main.querySelectorAll('[name=passages]').forEach(el => el.addEventListener('change', () => { reset(); $('#ai-feedback').textContent = '原文选择已变更，请重新生成 AI 草稿或继续手动核查。'; }));
  const generate = $('#generate-ai');
  if (!generate) return;
  generate.onclick = async () => {
    const indices = [...main.querySelectorAll('[name=passages]:checked')].map(el=>Number(el.value));
    if (!$('#ai-consent').checked) { $('#ai-feedback').textContent = '请先同意发送问题和所选原文给 AI 服务'; return; }
    if (!indices.length || indices.length > 10) { $('#ai-feedback').textContent = '请选择 1–10 段核查依据'; return; }
    const serial = state.route;
    generate.disabled = true;
    form.querySelector('[type=submit]').disabled = true;
    $('#ai-feedback').textContent = '正在整理条件，请稍候…';
    reset();
    try {
      const draft = await api(`/api/documents/${encodeURIComponent(docId)}/ai-draft`, {question:result.question,passages:indices,consent:true,language:I18n.language});
      if (serial !== state.route || !section.isConnected) return;
      const current = [...main.querySelectorAll('[name=passages]:checked')].map(el=>Number(el.value));
      if (JSON.stringify(current) !== JSON.stringify(indices)) throw new Error('原文选择已变更，请重新生成 AI 草稿或继续手动核查。');
      state.documentDraft.ai = draft;
      $('#ai-feedback').textContent = '草稿已生成。请编辑、勾选需要的条件，确认后继续核查。';
      $('#ai-conditions').innerHTML = draft.conditions.map((c,i)=>`<div class="ai-condition"><label class="check-label"><input type="checkbox" name="ai-keep" value="${i}" checked><span>保留此条件</span></label><label class="field"><span>条件描述（可编辑）</span><textarea data-ai-label="${i}" maxlength="300" data-no-translate>${e(c.label)}</textarea></label>${c.source_indices.map(index=>{const p=result.matches.find(p=>p.index===index);return `<details><summary><span>查看引用原文</span> · <span data-no-translate>${e(p.kind === 'page' ? 'Page' : 'Paragraph')} ${e(p.number)}</span></summary><blockquote data-no-translate>${e(p.text)}</blockquote></details>`;}).join('')}</div>`).join('') + '<label class="check-label"><input type="checkbox" id="ai-confirm"><span>我已对照原文检查并确认所选条件，继续逐项核查。</span></label><button type="button" class="text-button" id="discard-ai">放弃 AI 草稿，使用原文手动核查</button>';
      $('#discard-ai').onclick = () => { reset(); $('#ai-feedback').textContent = '已切换为手动核查。'; };
    } catch (err) { if (serial === state.route && section.isConnected) $('#ai-feedback').textContent = err.message; }
    finally { if (serial === state.route && section.isConnected) { generate.disabled=false; form.querySelector('[type=submit]').disabled=false; } }
  };
}

function documentReview(s, summary) {
  if (s.ai_assessed) return aiDocumentReview(s, summary);
  main.innerHTML = `${steps(summary ? 3 : 2)}<div class="page-title"><div><h1>${summary ? '把这次核查，完整留下。' : '条件，一条一条核对。'}</h1><p data-no-translate>${e(s.question)}</p></div>${isSaved(s) ? badge('met','已保存') : ''}</div><div class="notice"><p>依据用户上传文章进行人工辅助核查，不是自动资格判定；来源权威性、适用范围和遗漏条件仍需核实。</p><strong>${e(s.conclusion)}</strong></div>`;
  if (s.ai_answer) main.innerHTML += renderAIAnswer(s.ai_answer);
  if (s.ai_assessed) main.innerHTML += '<p class="notice info">AI 已沿用原文条件，结合你确认的背景填写初步判断与理由。请核对并修改；初步判断不等于已确认结论。</p>';
  else if (s.ai_assisted) main.innerHTML += '<p class="notice info">条件清单由 AI 辅助整理并经用户编辑确认；仍需核对原文，不代表正式资格判定。</p>';
  if (summary) {
    main.innerHTML += `<section class="panel"><h2>个人背景</h2><p data-no-translate>${e(s.profile.background)}</p><p>${s.scope_confirmed ? '已由你确认适用范围' : '适用范围仍待确认'}</p></section><div class="summary-stats">${Object.keys(statusNames).map(st => `<div class="stat"><strong>${s.checks.filter(c=>c.status===st).length}</strong><span>${statusNames[st]}</span></div>`).join('')}</div>${s.checks.map(c => `<article class="panel"><h2 data-no-translate>${e(c.label)}</h2>${badge(c.status)}${c.pending_status ? `<p class="notice"><span>初步判断（未经人工确认）：</span><span>${e(statusNames[c.pending_status])}</span></p>` : ''}<h3>个人情况</h3><p data-no-translate>${e(c.value)}</p><h3>判断依据／后续待办</h3><p data-no-translate>${e(c.reason)}</p>${s.sources.filter(src=>c.sources.includes(src.id)).map(src=>sourceButton(src,s)).join('')}<blockquote data-no-translate class="document-excerpt">${e(c.requirement)}</blockquote></article>`).join('')}<section class="panel"><div class="actions"><button class="primary" data-action="save">保存核查记录</button><a class="secondary" href="/api/sessions/${s.id}/export?lang=${I18n.language === 'en' ? 'en' : 'zh-CN'}" download>导出文本</a><button class="secondary" data-action="print">打印 / 保存 PDF</button><a class="text-button" href="#result/${s.id}">返回修改，生成新记录</a></div><p>保存后可从“已保存的核查”重开。删除上传文章不会删除已保存核查中的原文快照。</p></section>`;
    return;
  }
  main.innerHTML += `<form id="document-check-form"><section class="panel"><label class="field">个人背景<textarea name="background" maxlength="3000" required>${e(s.profile.background)}</textarea></label><label class="check-label"><input name="scope" type="checkbox" ${s.scope_confirmed ? 'checked' : ''}><span>我已核对发布单位、版本、生效日期及适用范围，并确认这些条件适用于本次核查。</span></label><p>${s.ai_assessed ? '可直接生成摘要；未人工核实的判断会保留为初步判断，原文可按需查看。' : '逐条打开原文，填写个人情况及判断依据；无法判断时保留待确认。缺失信息不会视为满足。'}</p></section>${s.checks.map((c,i) => `<fieldset class="panel" data-check="${e(c.id)}"><legend data-no-translate>${e(c.label)}</legend>${s.sources.filter(src=>c.sources.includes(src.id)).map(src=>sourceButton(src,s)).join('')}${c.ai_suggested_status ? `<p class="hint">AI 初步判断：${e(statusNames[c.ai_suggested_status])}</p>` : ''}<p class="hint">${s.ai_assessed ? '无需逐条打开原文即可生成摘要；未核实的判断不会标记为已确认。' : '打开原文核对后，再标记满足或不满足。'}</p><label class="field">个人情况<textarea name="value-${i}" maxlength="1000">${e(c.value)}</textarea></label><label class="field">核查状态<select name="status-${i}">${Object.keys(statusNames).map(st=>`<option value="${st}" ${st===(s.ai_assessed && !s.ai_reviewed ? (c.pending_status || c.ai_suggested_status) : c.status)?'selected':''}>${e(statusNames[st])}</option>`).join('')}</select></label><label class="field">判断依据／后续待办<textarea name="reason-${i}" maxlength="1000">${e(c.reason)}</textarea></label></fieldset>`).join('')}<p role="alert"></p><button type="submit" class="primary">生成核查摘要</button></form>`;
}

document.addEventListener('submit', async event => {
  const form = event.target;
  if (!['document-background', 'document-check-form'].includes(form.id)) return;
  event.preventDefault();
  const data = new FormData(form);
  const button = form.querySelector('[type=submit]');
  const serial = state.route;
  button.disabled = true;
  try {
    let record;
    if (form.id === 'document-background') {
      const draft = state.documentDraft;
      const payload = {question: draft.question, background: data.get('background'), passages: data.getAll('passages').map(Number)};
      if (draft.answerId) payload.answer_id = draft.answerId;
      if (draft.automaticEvidence) { payload.automatic_evidence = true; payload.ai_assess = true; payload.consent = true; payload.language = I18n.language; delete payload.passages;
        button.textContent = 'AI 正在逐项核对条件与背景…'; }
      if (draft.ai) {
        if (!$('#ai-confirm')?.checked) throw new Error('请先确认 AI 整理的条件，或改用手动核查');
        payload.conditions = [...main.querySelectorAll('[name=ai-keep]:checked')].map(el => ({...draft.ai.conditions[Number(el.value)],label:main.querySelector(`[data-ai-label="${el.value}"]`).value}));
        if (!payload.conditions.length) throw new Error('请至少保留一项条件，或改用手动核查');
        payload.draft_token = draft.ai.draft_token;
        payload.ai_confirmed = true;
      }
      record = await api(`/api/documents/${encodeURIComponent(draft.docId)}/review`, payload);
    } else {
      const s = state.session;
      record = await api(`/api/sessions/${s.id}/verify-document`, {background: data.get('background'), scope_confirmed: data.has('scope'), checks: s.checks.map((c,i)=>({id:c.id,value:data.get(`value-${i}`),status:data.get(`status-${i}`),reason:data.get(`reason-${i}`),confirmed:form.querySelector(`[data-check="${c.id}"]`)?.dataset.confirmed === 'true'}))});
    }
    if (serial !== state.route) return;
    state.session = record;
    location.hash = `${form.id === 'document-background' ? 'result' : 'review'}/${record.id}`;
  } catch (err) { if (serial === state.route) form.querySelector('[role=alert]').textContent = err.message; }
  finally { button.disabled = false; if (form.id === 'document-background' && state.documentDraft?.automaticEvidence) button.textContent = '确认背景并让 AI 逐项核查'; }
});

function aiDocumentReview(s, summary) {
  const confirmed = s.checks.filter(c=>c.user_confirmed).length;
  const choice = c => c.user_confirmed ? c.status : (c.pending_status || c.ai_suggested_status || c.status);
  const evidence = c => `<details class="review-evidence"><summary>查看原文依据 <span>↗</span></summary>${s.sources.filter(src=>c.sources.includes(src.id)).map(src=>`<div><h4 data-no-translate>${e(src.title)}</h4><blockquote data-no-translate>${e(src.text)}</blockquote></div>`).join('')}</details>`;
  main.innerHTML = `${steps(summary ? 3 : 2)}<div class="review-heading page-title"><div><div class="eyebrow">${summary ? 'YOUR REVIEW / 04' : 'AI REVIEW / 03'}</div><h1>${summary ? '判断与依据，整理好了。' : 'AI 已核对，等你确认。'}</h1><p>${summary ? '保留每项判断、你的确认，以及仍需跟进的内容。' : '查看 AI 给出的条件与理由，修改后点击「确认此项判断」。'}</p></div>${isSaved(s) ? badge('met','已保存') : ''}<a class="text-button" href="#home">开始新核查 ↗</a></div><section class="review-overview"><div><span class="small-label">YOUR QUESTION</span><p data-no-translate>${e(s.question)}</p></div><div class="review-progress"><strong id="review-confirm-count">${confirmed} / ${s.checks.length}</strong><span>已确认判断</span><progress id="review-confirm-progress" value="${confirmed}" max="${s.checks.length}"></progress></div></section>`;
  if (summary) {
    main.innerHTML += `<div class="review-summary-banner"><span class="review-seal" aria-hidden="true">${confirmed === s.checks.length ? '✓' : '◷'}</span><div><h2>${confirmed === s.checks.length ? '你已确认全部判断' : '部分判断仍等待你的确认'}</h2><p>${e(s.conclusion)}</p><small>${s.scope_confirmed ? '已由你确认适用范围' : '适用范围仍待确认'}</small></div></div><div class="review-cards">${s.checks.map((c,i)=>`<article class="review-card ${c.user_confirmed ? 'is-confirmed' : ''}"><div class="review-card-top"><span class="review-number">${String(i+1).padStart(2,'0')}</span><h2 data-no-translate>${e(c.label)}</h2>${badge(c.user_confirmed ? c.status : 'unresolved', c.user_confirmed ? '你已确认' : '待你确认')}</div><div class="review-verdict"><span>${c.user_confirmed ? '已确认判断' : '初步判断'}</span>${badge(choice(c))}</div><div class="review-reading"><div><h3>个人情况</h3><p data-no-translate>${e(c.value || '—')}</p></div><div><h3>判断依据／后续待办</h3><p data-no-translate>${e(c.reason || '—')}</p></div></div>${evidence(c)}</article>`).join('')}</div><section class="review-footer"><div><strong>${isSaved(s) ? '已保存至你的空间' : '保存这份核查，方便下次继续。'}</strong><p>你的确认不代表正式资格认定。</p></div><div class="actions"><a class="secondary" href="#result/${s.id}">返回确认或修改</a><button class="primary" data-action="save">保存核查记录</button><a class="text-button" href="/api/sessions/${s.id}/export?lang=${I18n.language === 'en' ? 'en' : 'zh-CN'}" download>导出文本</a><button class="text-button" data-action="print">打印 / 保存 PDF</button></div></section>`;
  } else {
    main.innerHTML += `<form id="document-check-form"><details class="review-context"><summary>查看或修改个人背景</summary><label class="field">个人背景<textarea name="background" maxlength="3000" required>${e(s.profile.background)}</textarea></label><label class="check-label"><input name="scope" type="checkbox" ${s.scope_confirmed ? 'checked' : ''}><span>我已核对并确认这些条件的适用范围（可选）。</span></label></details><div class="review-cards">${s.checks.map((c,i)=>`<fieldset class="review-card ${c.user_confirmed ? 'is-confirmed' : ''}" data-check="${e(c.id)}" data-confirmed="${!!c.user_confirmed}"><legend class="visually-hidden" data-no-translate>${e(c.label)}</legend><div class="review-card-top"><span class="review-number">${String(i+1).padStart(2,'0')}</span><h2 data-no-translate>${e(c.label)}</h2><span class="confirmation-label">${c.user_confirmed ? '你已确认' : '待你确认'}</span></div><div class="review-verdict"><span>AI 初步判断</span>${badge(c.ai_suggested_status)}</div><div class="review-edit-grid"><label class="field">个人情况<textarea name="value-${i}" maxlength="1000">${e(c.value)}</textarea></label><label class="field">判断依据／后续待办<textarea name="reason-${i}" maxlength="1000">${e(c.reason)}</textarea></label></div>${evidence(c)}<div class="review-card-actions"><label class="review-status">我的判断<select name="status-${i}">${Object.keys(statusNames).map(st=>`<option value="${st}" ${st===choice(c)?'selected':''}>${e(statusNames[st])}</option>`).join('')}</select></label><button type="button" class="${c.user_confirmed ? 'secondary' : 'primary'}" data-confirm-check aria-pressed="${!!c.user_confirmed}">${c.user_confirmed ? '已确认 · 点击撤销' : '确认此项判断'}</button></div></fieldset>`).join('')}</div><div class="review-footer"><div><strong>确认你的判断，再留下记录。</strong><p>未确认项也可进入摘要，并保留待确认标记。</p></div><div class="actions"><button type="button" class="secondary" id="confirm-all-checks">确认全部判断</button><button type="submit" class="primary">生成核查摘要 →</button></div><p class="error" role="alert"></p></div></form>`;
    const form = $('#document-check-form');
    const setConfirmed = (card, value) => {
      card.dataset.confirmed = String(value);
      card.classList.toggle('is-confirmed', value);
      const button = card.querySelector('[data-confirm-check]');
      button.textContent = value ? '已确认 · 点击撤销' : '确认此项判断';
      button.className = value ? 'secondary' : 'primary';
      button.setAttribute('aria-pressed',String(value));
      card.querySelector('.confirmation-label').textContent = value ? '你已确认' : '待你确认';
      const count = form.querySelectorAll('[data-confirmed=true]').length;
      $('#review-confirm-count').textContent = `${count} / ${s.checks.length}`;
      $('#review-confirm-progress').value = count;
    };
    form.querySelectorAll('[data-confirm-check]').forEach(button=>button.onclick=()=>{const card=button.closest('[data-check]');setConfirmed(card,card.dataset.confirmed!=='true');});
    $('#confirm-all-checks').onclick=()=>form.querySelectorAll('[data-check]').forEach(card=>setConfirmed(card,true));
    form.addEventListener('input',event=>{
      if (event.target.name==='background') form.querySelectorAll('[data-check]').forEach(card=>setConfirmed(card,false));
      else { const card=event.target.closest('[data-check]'); if(card) setConfirmed(card,false); }
    });
  }
  const appendix = document.createElement('details');
  appendix.className='review-context review-appendix';
  appendix.innerHTML=`<summary>查看最初的 AI 回答与背景</summary><p data-no-translate>${e(s.profile.background)}</p>${s.ai_answer ? renderAIAnswer(s.ai_answer) : ''}`;
  main.append(appendix);
}
