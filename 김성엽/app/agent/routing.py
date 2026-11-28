MAX_CLARIFICATIONS = 2
MAX_RETRIES = 2
MAX_REWRITES = 2
MAX_REVISIONS = 2
MAX_DIAGNOSTICS = 1


def ask_or_escalate(s):
    c = s.get('classification', {})
    if c.get('questions') and s.get('clarification_count', 0) < MAX_CLARIFICATIONS:
        return 'ask'
    return 'escalate'


def after_classify(s):
    c = s['classification']
    if c['category'] == 'out_of_scope':
        return 'escalate'
    if c.get('search_ready', False) and any(q.strip() for q in s.get('search_queries', [])):
        return 'search'
    if c['category'] == 'feature_request':
        return 'escalate'
    return ask_or_escalate(s)


def after_answer(s):
    return 'classify' if not s.get('hold_reason') else 'hold'


def after_evidence(s):
    if s.get('evidence_assessment', {}).get('clarification_needed'):
        return ask_or_escalate(s)
    if s['evidence_sufficient']:
        return 'draft'
    return 'refine' if s['retry_count'] < MAX_RETRIES else ask_or_escalate(s)


def after_search_refine(s):
    # If the model cannot produce a new query, ask rather than looping.
    return 'search' if s['search_queries'] else ask_or_escalate(s)


def after_refine(s):
    # Keep the original post-failed-remedy diagnostic exit behavior.
    return 'search' if s['search_queries'] else 'escalate'


def after_validation(s):
    if s['validation_result']['passed']:
        return 'review'
    return 'rewrite' if s['rewrite_count'] < MAX_REWRITES else 'escalate'


def after_review(s):
    if s['review_status'] == 'APPROVED':
        return {'escalate':'escalate', 'duplicate_candidate':'duplicate', 'guide':'confirm'}[s['draft_report']['next_action']]
    if s['review_status'] == 'REVISION_REQUESTED' and s['revision_count'] < MAX_REVISIONS:
        return 'revise'
    return 'hold'


def after_confirmation(s):
    if s['execution_status'] == 'RESOLVED':
        return 'finalize'
    if s['execution_status'] == 'UNCONFIRMED':
        return 'finalize'
    if s['resolution_feedback'] and s['diagnostic_count'] < MAX_DIAGNOSTICS:
        return 'diagnose'
    return 'escalate'
