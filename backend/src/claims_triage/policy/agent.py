import os
from claims_triage.policy.engine import PolicyWorkflow
from claims_triage.policy.models import PolicyAnalysis


def configured_workflow():
    from claims_triage.mcp_tools.integration import collect_mcp_evidence
    mode=os.getenv('POLICY_ANALYSIS_MODE','deterministic')
    if mode=='deterministic':
        return PolicyWorkflow(collector=collect_mcp_evidence)
    if mode!='llm' or os.getenv('POLICY_ENABLE_LIVE_ANALYSIS')!='true':
        raise ValueError('Invalid or ungated policy analysis mode')
    from claims_triage.policy.llm import OpenAIAnalyzer
    return PolicyWorkflow(analyzer=OpenAIAnalyzer(enabled=True), collector=collect_mcp_evidence)


def run_policy_agent(claim,document,workflow=None):
    from claims_triage.schemas import AgentName,AgentResult
    try:
        analysis=(workflow or configured_workflow()).run(claim,document)
    except Exception:
        analysis=PolicyAnalysis(status='analysis_failed',support_status='retrieval_or_analysis_failure',
            policy_selection=claim.policy_selection,error_codes=['policy_configuration_or_runtime_failure'],
            human_review_reasons=['Policy analysis could not run; human review required.'])
    status='completed' if analysis.status=='completed' else 'not_configured' if analysis.status=='abstained' else 'failed'
    return AgentResult(agent=AgentName.POLICY,status=status,
        summary='Evidence-grounded policy review; no insurance decision made.' if status=='completed' else 'Policy analysis abstained or failed; human review required.',
        flags=list(dict.fromkeys(['policy_review_required',*document.flags,*analysis.error_codes,
            *(['policy_abstention'] if analysis.status!='completed' else [])])),
        policy_analysis=analysis)
