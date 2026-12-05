"""Guided, evidence-backed reviews of uploaded articles (no inferred eligibility)."""
import copy
import secrets

import backend
import documents
import ai_service


def text(value, label, maximum, required=True):
    if not isinstance(value, str) or len(value.strip()) > maximum or (required and not value.strip()):
        raise ValueError(label)
    return value.strip()


def validate_indices(document, indices):
    if not isinstance(indices, list) or not 1 <= len(indices) <= 10 or len(set(str(i) for i in indices)) != len(indices):
        raise ValueError('请选择 1–10 段核查依据')
    if any(type(i) is not int or not 0 <= i < len(document['passages']) for i in indices):
        raise ValueError('来源位置无效')
    return indices


def start(owner, doc_id, data):
    document = documents.get(owner, doc_id)
    question = text(data.get('question'), '请输入核查问题', 300)
    background = text(data.get('background'), '请填写与你的问题相关的个人背景', 3000)
    indices = validate_indices(document, data.get('passages'))
    sources, checks = [], []
    for index in indices:
        p = document['passages'][index]
        source_id = 'article-' + str(index)
        title = document['name'] + ' · ' + ('Page ' if p['kind'] == 'page' else 'Paragraph ') + str(p['number'])
        sources.append({'id': source_id, 'title': title, 'filename': document['name'], 'text': p['text'],
                        'issuer': '用户上传 · 未核实', 'version': '未提供', 'effective': '未提供', 'scope': '待确认'})
        checks.append({'id': source_id, 'label': title, 'requirement': p['text'], 'value': '',
                       'status': 'missing', 'reason': '', 'sources': [source_id]})
    if 'conditions' in data:
        conditions = ai_service.validate_conditions(data['conditions'], set(indices))
        checks = [{'id': 'condition-' + str(n), 'label': c['label'],
                   'requirement': '\n\n'.join(document['passages'][i]['text'] for i in c['source_indices']),
                   'value': '', 'status': 'missing', 'reason': '',
                   'sources': ['article-' + str(i) for i in c['source_indices']]}
                  for n, c in enumerate(conditions)]
    record = {'id': secrets.token_hex(16), 'kind': 'document', 'document_id': doc_id,
              'question': question, 'profile': {'background': background}, 'checks': checks,
              'sources': sources, 'opened_sources': [], 'scope_confirmed': False,
              'created_at': backend.now(), 'conclusion': '尚有条件需要补充或确认。',
              'disclaimer': '依据用户上传文章进行人工辅助核查，不是自动资格判定；来源权威性、适用范围和遗漏条件仍需核实。'}
    record['ai_assisted'] = 'conditions' in data
    return backend.persist(record, owner=owner)


def verify(owner, sid, data):
    previous = backend.get_session(sid, owner=owner)
    if previous.get('kind') != 'document':
        raise ValueError('此接口仅用于文章核查')
    entries = data.get('checks')
    if not isinstance(entries, list) or len(entries) != len(previous['checks']):
        raise ValueError('请逐项完成核查')
    record = copy.deepcopy(previous)
    record['profile']['background'] = text(data.get('background'), '请填写与你的问题相关的个人背景', 3000)
    scope = data.get('scope_confirmed') is True
    record['scope_confirmed'] = scope
    for check, entry in zip(record['checks'], entries):
        if not isinstance(entry, dict) or entry.get('id') != check['id']:
            raise ValueError('核查条件不匹配')
        value = text(entry.get('value', ''), '个人情况最多 1000 字', 1000, False)
        reason = text(entry.get('reason', ''), '判断依据最多 1000 字', 1000, False)
        status = entry.get('status', 'unresolved')
        if status not in {'met', 'unmet', 'missing', 'unresolved'}:
            raise ValueError('核查状态无效')
        if status in {'met', 'unmet'} and (not scope or not value or not reason or not all(src in record['opened_sources'] for src in check['sources'])):
            raise ValueError('标记满足或不满足前，请打开原文、确认适用范围并填写个人情况与判断依据')
        check.update(value=value, reason=reason, status='missing' if not value else status)
    if not scope or any(c['status'] in {'missing', 'unresolved'} for c in record['checks']):
        record['conclusion'] = '尚有条件需要补充或确认。'
    elif any(c['status'] == 'unmet' for c in record['checks']):
        record['conclusion'] = '你标记了未满足的条件，请核对例外与后续补救方式。'
    else:
        record['conclusion'] = '你已完成所选条件的对照；不代表满足文章中的全部要求或获得正式资格。'
    record['id'] = secrets.token_hex(16)
    record['created_at'] = backend.now()
    return backend.persist(record, owner=owner)


def export(record, language):
    en = language == 'en'
    labels = {'met': 'Met', 'unmet': 'Not met', 'missing': 'Not provided', 'unresolved': 'Unresolved'} if en else {'met': '满足', 'unmet': '不满足', 'missing': '未提供', 'unresolved': '待确认'}
    lines = ['Policy-Assist · Article review' if en else 'Policy-Assist · 文章核查',
             'Guided self-assessment, not an automated eligibility decision. Verify source authority, scope and omitted conditions.' if en else record['disclaimer'],
             record['question'], record['profile']['background'],
             backend.translate(record['conclusion']) if en else record['conclusion'],
             ('Scope confirmed: ' if en else '已确认适用范围：') + str(record['scope_confirmed']), record['created_at'], '']
    if record.get('ai_assisted'):
        lines.append('AI-assisted checklist, edited/confirmed by the user; quotes are original source text.' if en else '条件清单由 AI 辅助整理并经用户编辑确认；引用内容为原文。')
    for check in record['checks']:
        lines += [f"[{labels[check['status']]}] {check['label']}",
                  ('Source condition: ' if en else '原文条件：') + check['requirement'],
                  ('Your details: ' if en else '个人情况：') + check['value'],
                  ('Your reasoning / follow-up: ' if en else '判断依据／后续待办：') + check['reason'], '']
    lines += ['Source snapshots (original language):' if en else '原文快照：']
    for source in record['sources']:
        lines += [source['title'], ('Opened: ' if en else '已打开：') + str(source['id'] in record['opened_sources']), source['text'], '']
    return '\n'.join(lines)
