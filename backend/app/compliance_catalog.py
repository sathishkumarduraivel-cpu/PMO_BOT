"""Built-in compliance packs and project types.

Controls are short PMO-level paraphrases meant for delivery tracking (what a
project must show evidence for), not the legal text of each standard.  Each
organisation should review and extend them, or upload its own framework.

control tuple: (ref, title, domain, phase, evidence, severity)
"""
from __future__ import annotations

FRAMEWORKS: dict[str, dict] = {
    "HIPAA": {
        "name": "HIPAA Security & Privacy Rules", "category": "Healthcare", "version": "45 CFR 160/164",
        "description": "Protects electronic protected health information (ePHI) in US healthcare.",
        "controls": [
            ("164.308(a)(1)", "Security risk analysis performed for systems holding ePHI", "Administrative", "Planning", "Risk assessment report", "CRITICAL"),
            ("164.308(a)(3)", "Workforce access to ePHI authorised and reviewed", "Administrative", "Execution", "Access approval records", "HIGH"),
            ("164.308(a)(5)", "Security awareness training completed by project team", "Administrative", "Initiation", "Training completion log", "MEDIUM"),
            ("164.308(b)(1)", "Business Associate Agreements signed with every vendor touching PHI", "Administrative", "Initiation", "Signed BAAs", "CRITICAL"),
            ("164.310(d)(1)", "Device and media controls for hardware storing ePHI", "Physical", "Execution", "Asset / disposal register", "HIGH"),
            ("164.312(a)(1)", "Unique user IDs, emergency access and automatic logoff", "Technical", "Execution", "IAM configuration evidence", "HIGH"),
            ("164.312(b)", "Audit controls record access to ePHI", "Technical", "Execution", "Audit log samples", "HIGH"),
            ("164.312(e)(1)", "ePHI encrypted in transit and at rest", "Technical", "Execution", "Encryption config / TLS scan", "CRITICAL"),
            ("164.502(b)", "Minimum necessary PHI used in test and reporting data", "Privacy", "Execution", "Data masking approach", "HIGH"),
            ("164.404", "Breach notification procedure defined for the project", "Breach", "Planning", "Incident / breach runbook", "HIGH"),
        ]},
    "HITECH": {
        "name": "HITECH Act", "category": "Healthcare", "version": "2009",
        "description": "Extends HIPAA enforcement and breach notification to business associates.",
        "controls": [
            ("HT-01", "Business associates contractually bound to HIPAA security obligations", "Contracts", "Initiation", "BAA clauses", "HIGH"),
            ("HT-02", "Breach discovery and notification timeline rehearsed", "Breach", "Planning", "Tabletop exercise record", "MEDIUM"),
            ("HT-03", "Accounting of disclosures available for EHR systems", "Privacy", "Execution", "Disclosure log", "MEDIUM"),
        ]},
    "FDA_P11": {
        "name": "FDA 21 CFR Part 11", "category": "Healthcare", "version": "Part 11",
        "description": "Electronic records and signatures in regulated life-science systems.",
        "controls": [
            ("11.10(a)", "System validation (IQ/OQ/PQ) documented", "Validation", "Execution", "Validation package", "CRITICAL"),
            ("11.10(e)", "Secure, time-stamped audit trails for record changes", "Records", "Execution", "Audit trail test", "HIGH"),
            ("11.50", "Electronic signatures show signer, time and meaning", "Signatures", "Execution", "Signature manifest test", "HIGH"),
            ("11.10(d)", "Access limited to authorised individuals", "Access", "Execution", "Access review", "HIGH"),
        ]},
    "OWASP": {
        "name": "OWASP Top 10 / ASVS", "category": "Security", "version": "Top 10 2021 / ASVS 4",
        "description": "Application security baseline for any software that ships.",
        "controls": [
            ("A01", "Broken access control: authorisation checks on every endpoint", "AppSec", "Execution", "Authz test results", "CRITICAL"),
            ("A02", "Cryptographic failures: strong TLS and encryption of sensitive data", "AppSec", "Execution", "Crypto review", "HIGH"),
            ("A03", "Injection: parameterised queries and input validation", "AppSec", "Execution", "SAST report", "CRITICAL"),
            ("A04", "Insecure design: threat model completed", "Design", "Planning", "Threat model", "HIGH"),
            ("A05", "Security misconfiguration: hardened baseline configs", "Config", "Execution", "Config scan", "HIGH"),
            ("A06", "Vulnerable components: dependency scanning in CI", "Supply chain", "Continuous", "SCA report", "HIGH"),
            ("A07", "Identification and authentication failures: MFA / session controls", "AppSec", "Execution", "Auth test", "HIGH"),
            ("A08", "Software and data integrity: signed builds, protected pipeline", "Supply chain", "Execution", "Pipeline controls", "MEDIUM"),
            ("A09", "Logging and monitoring of security events", "Ops", "Execution", "SIEM onboarding", "MEDIUM"),
            ("A10", "SSRF protections for outbound requests", "AppSec", "Execution", "DAST report", "MEDIUM"),
            ("ASVS-PT", "Penetration test before go-live, criticals closed", "Assurance", "Closure", "Pen-test report + retest", "CRITICAL"),
        ]},
    "PCI_DSS": {
        "name": "PCI DSS", "category": "Finance", "version": "v4.0",
        "description": "Protects cardholder data for any system that stores, processes or transmits it.",
        "controls": [
            ("Req 1", "Network security controls segment the cardholder data environment", "Network", "Execution", "Firewall rules / segmentation test", "CRITICAL"),
            ("Req 3", "Stored account data protected (truncate, tokenise, encrypt)", "Data", "Execution", "Data-flow + encryption evidence", "CRITICAL"),
            ("Req 4", "Strong cryptography over open networks", "Data", "Execution", "TLS scan", "HIGH"),
            ("Req 6", "Secure development and change control for payment apps", "AppSec", "Execution", "SDLC + code review evidence", "HIGH"),
            ("Req 7-8", "Need-to-know access and MFA into the CDE", "Access", "Execution", "Access matrix", "HIGH"),
            ("Req 10", "Audit logs of all access to cardholder data", "Monitoring", "Execution", "Log review records", "HIGH"),
            ("Req 11", "Quarterly vulnerability scans and annual pen test", "Testing", "Continuous", "ASV scan reports", "HIGH"),
            ("Req 12", "Third-party service providers' PCI status tracked", "Governance", "Initiation", "AOC from providers", "MEDIUM"),
        ]},
    "SOX": {
        "name": "SOX IT General Controls", "category": "Finance", "version": "Section 404",
        "description": "Controls over systems that affect financial reporting.",
        "controls": [
            ("ITGC-AC", "Access to financial systems approved, reviewed quarterly", "Access", "Execution", "Access review sign-off", "HIGH"),
            ("ITGC-CM", "Changes to financial systems tested and approved before production (CAB)", "Change", "Execution", "Change tickets with approvals", "CRITICAL"),
            ("ITGC-SoD", "Segregation of duties between developers and deployers", "Access", "Planning", "SoD matrix", "HIGH"),
            ("ITGC-OPS", "Batch jobs and interfaces monitored, failures resolved", "Operations", "Execution", "Job monitoring evidence", "MEDIUM"),
            ("ITGC-DM", "Data migration reconciliations signed off by finance", "Data", "Closure", "Reconciliation report", "CRITICAL"),
        ]},
    "GLBA": {
        "name": "GLBA Safeguards Rule", "category": "Finance", "version": "16 CFR 314",
        "description": "Safeguards for customer financial information.",
        "controls": [
            ("GLBA-1", "Qualified individual oversees the information security program", "Governance", "Initiation", "Named owner", "MEDIUM"),
            ("GLBA-2", "Customer information inventoried and encrypted", "Data", "Execution", "Data inventory", "HIGH"),
            ("GLBA-3", "Service providers monitored for safeguards", "Vendors", "Execution", "Vendor reviews", "MEDIUM"),
        ]},
    "GDPR": {
        "name": "EU GDPR", "category": "Privacy", "version": "2016/679",
        "description": "Personal data of people in the EU.",
        "controls": [
            ("Art 5", "Lawful basis and purpose limitation documented", "Privacy", "Initiation", "Record of processing", "HIGH"),
            ("Art 25", "Privacy by design and default in the solution", "Design", "Planning", "Design review", "HIGH"),
            ("Art 28", "Data processing agreements with processors", "Contracts", "Initiation", "Signed DPAs", "HIGH"),
            ("Art 30", "Record of processing activities updated", "Records", "Execution", "RoPA entry", "MEDIUM"),
            ("Art 32", "Appropriate security of processing", "Security", "Execution", "Security controls evidence", "HIGH"),
            ("Art 33", "72-hour breach notification process", "Breach", "Planning", "Incident runbook", "HIGH"),
            ("Art 35", "DPIA completed for high-risk processing", "Privacy", "Planning", "DPIA", "CRITICAL"),
            ("Art 44", "Cross-border transfer mechanism in place", "Transfers", "Planning", "SCCs / adequacy", "HIGH"),
        ]},
    "DPDP": {
        "name": "India DPDP Act", "category": "Privacy", "version": "2023",
        "description": "Digital personal data of individuals in India.",
        "controls": [
            ("DPDP-4", "Processing only for lawful purpose with notice and consent", "Consent", "Planning", "Consent flow / notice", "HIGH"),
            ("DPDP-8", "Reasonable security safeguards to prevent breach", "Security", "Execution", "Security evidence", "HIGH"),
            ("DPDP-8(6)", "Breach intimation to Board and affected principals", "Breach", "Planning", "Breach runbook", "HIGH"),
            ("DPDP-8(7)", "Erase data when purpose is served", "Retention", "Closure", "Retention / deletion plan", "MEDIUM"),
            ("DPDP-11", "Data principal rights (access, correction, erasure) supported", "Rights", "Execution", "Rights request process", "MEDIUM"),
        ]},
    "CCPA": {
        "name": "CCPA / CPRA", "category": "Privacy", "version": "2023",
        "description": "Personal information of California residents.",
        "controls": [
            ("CCPA-1", "Notice at collection and privacy policy updated", "Notice", "Planning", "Policy diff", "MEDIUM"),
            ("CCPA-2", "Do-not-sell / share opt-out honoured", "Rights", "Execution", "Opt-out test", "HIGH"),
            ("CCPA-3", "Consumer request workflows (access / delete) tested", "Rights", "Execution", "DSR test", "MEDIUM"),
        ]},
    "ISO27001": {
        "name": "ISO/IEC 27001", "category": "Security", "version": "2022 Annex A",
        "description": "Information security management system controls.",
        "controls": [
            ("A.5.1", "Information security policies apply to the project", "Organisational", "Initiation", "Policy acknowledgement", "MEDIUM"),
            ("A.5.8", "Information security in project management (risk + requirements)", "Organisational", "Planning", "Security requirements", "HIGH"),
            ("A.5.19", "Supplier security requirements agreed", "Suppliers", "Initiation", "Supplier contracts", "HIGH"),
            ("A.5.23", "Cloud services security assessed", "Cloud", "Planning", "Cloud assessment", "HIGH"),
            ("A.8.8", "Technical vulnerabilities managed", "Technical", "Continuous", "Vuln reports", "HIGH"),
            ("A.8.25", "Secure development life cycle followed", "Technical", "Execution", "SDLC evidence", "HIGH"),
            ("A.8.32", "Change management applied", "Technical", "Execution", "Change records", "MEDIUM"),
            ("A.5.30", "ICT readiness for business continuity", "Continuity", "Closure", "DR test", "HIGH"),
        ]},
    "SOC2": {
        "name": "SOC 2 (Trust Services Criteria)", "category": "Security", "version": "2017 TSC",
        "description": "Security, availability and confidentiality for service organisations.",
        "controls": [
            ("CC6.1", "Logical access controls over infrastructure and data", "Security", "Execution", "Access configs", "HIGH"),
            ("CC7.2", "System monitoring detects anomalies", "Security", "Execution", "Monitoring evidence", "MEDIUM"),
            ("CC8.1", "Changes authorised, tested and approved", "Change", "Execution", "Change tickets", "HIGH"),
            ("A1.2", "Backup and recovery tested", "Availability", "Closure", "Restore test", "HIGH"),
            ("C1.1", "Confidential information identified and protected", "Confidentiality", "Planning", "Data classification", "MEDIUM"),
        ]},
    "NIST_CSF": {
        "name": "NIST Cybersecurity Framework", "category": "Security", "version": "2.0",
        "description": "Govern, Identify, Protect, Detect, Respond, Recover.",
        "controls": [
            ("GV", "Cyber risk roles and responsibilities set for the initiative", "Govern", "Initiation", "RACI", "MEDIUM"),
            ("ID.AM", "Assets and data flows inventoried", "Identify", "Planning", "Asset inventory", "HIGH"),
            ("PR.AA", "Identity, authentication and access control", "Protect", "Execution", "IAM evidence", "HIGH"),
            ("DE.CM", "Continuous monitoring in place", "Detect", "Execution", "SIEM use cases", "MEDIUM"),
            ("RS.MA", "Incident response plan includes the new system", "Respond", "Closure", "IR plan update", "HIGH"),
            ("RC.RP", "Recovery plan tested", "Recover", "Closure", "DR test", "HIGH"),
        ]},
    "NIST_800_53": {
        "name": "NIST SP 800-53 / FedRAMP Moderate", "category": "Government", "version": "Rev 5",
        "description": "Security controls for US federal systems.",
        "controls": [
            ("AC-2", "Account management", "Access", "Execution", "Account procedures", "HIGH"),
            ("AU-6", "Audit record review and reporting", "Audit", "Execution", "Review records", "MEDIUM"),
            ("CA-2", "Control assessments before authorisation", "Assessment", "Closure", "SAR", "CRITICAL"),
            ("CM-3", "Configuration change control", "Config", "Execution", "Change records", "HIGH"),
            ("IR-4", "Incident handling capability", "Incident", "Planning", "IR plan", "HIGH"),
            ("SA-11", "Developer security testing", "Acquisition", "Execution", "Test evidence", "HIGH"),
            ("SC-8", "Transmission confidentiality and integrity", "Comms", "Execution", "TLS config", "HIGH"),
        ]},
    "ITIL_CHANGE": {
        "name": "ITIL 4 Change Enablement", "category": "Operations", "version": "ITIL 4",
        "description": "Change, release and cutover governance for infrastructure work.",
        "controls": [
            ("CHG-1", "Every production change has an approved RFC (CAB / ECAB)", "Change", "Execution", "Approved change tickets", "CRITICAL"),
            ("CHG-2", "Rollback plan documented and tested for major changes", "Change", "Execution", "Rollback test", "HIGH"),
            ("CHG-3", "Downtime window communicated to business", "Comms", "Execution", "Comms sent", "MEDIUM"),
            ("CHG-4", "Post-implementation review / RCA for failed changes", "Review", "Closure", "PIR / RCA", "MEDIUM"),
            ("REL-1", "Operational acceptance (handover to support) signed", "Release", "Closure", "OAT sign-off", "HIGH"),
        ]},
    "WCAG": {
        "name": "WCAG 2.2 AA Accessibility", "category": "Quality", "version": "2.2",
        "description": "Accessibility of user-facing digital products.",
        "controls": [
            ("1.4.3", "Text contrast meets 4.5:1", "Perceivable", "Execution", "Contrast audit", "MEDIUM"),
            ("2.1.1", "All functionality keyboard accessible", "Operable", "Execution", "Keyboard test", "HIGH"),
            ("4.1.2", "Name, role, value exposed to assistive tech", "Robust", "Execution", "Screen-reader test", "MEDIUM"),
        ]},
    "ISO9001": {
        "name": "ISO 9001 Quality Management", "category": "Quality", "version": "2015",
        "description": "Quality planning, control and improvement.",
        "controls": [
            ("8.1", "Project quality plan agreed", "Planning", "Planning", "Quality plan", "MEDIUM"),
            ("8.3", "Design and development reviews, verification and validation", "Design", "Execution", "Review minutes", "MEDIUM"),
            ("8.7", "Non-conforming outputs controlled", "Control", "Execution", "NC log", "MEDIUM"),
            ("10.2", "Corrective actions and lessons learned", "Improvement", "Closure", "Lessons learned", "LOW"),
        ]},
}

PROJECT_TYPES: list[dict] = [
    {"code": "HEALTHCARE", "name": "Healthcare & Life Sciences", "icon": "heart-pulse",
     "description": "EHR, patient data, clinical and medical-device software.",
     "required": ["HIPAA", "HITECH", "OWASP"], "recommended": ["ISO27001", "SOC2", "FDA_P11"],
     "pmo_type": "PROJECT", "methodology": "Hybrid", "delivery": "DEV",
     "ceremonies": ["Weekly status", "Privacy & security review", "CAB", "Steering committee (monthly)"]},
    {"code": "FINANCE", "name": "Banking, Finance & Insurance", "icon": "landmark",
     "description": "Payments, core banking, trading, financial reporting systems.",
     "required": ["PCI_DSS", "SOX", "OWASP"], "recommended": ["GLBA", "ISO27001", "SOC2"],
     "pmo_type": "PROJECT", "methodology": "Hybrid", "delivery": "DEV",
     "ceremonies": ["Weekly status", "CAB", "Risk & controls review", "Steering committee"]},
    {"code": "SECURITY", "name": "Cybersecurity Programme", "icon": "shield",
     "description": "SOC, IAM, zero-trust, security tooling roll-outs.",
     "required": ["ISO27001", "NIST_CSF"], "recommended": ["SOC2", "NIST_800_53", "OWASP"],
     "pmo_type": "PROJECT", "methodology": "Hybrid", "delivery": "INFRA",
     "ceremonies": ["Weekly status", "Threat review", "CAB"]},
    {"code": "SOFTWARE_DEV", "name": "Software / Product Development", "icon": "code",
     "description": "Web, mobile and platform engineering (Agile / SAFe).",
     "required": ["OWASP"], "recommended": ["ISO27001", "SOC2", "WCAG"],
     "pmo_type": "PROJECT", "methodology": "Agile", "delivery": "DEV",
     "ceremonies": ["Sprint planning", "Daily stand-up", "Sprint review", "Retrospective", "Scrum of scrums", "Defect triage"]},
    {"code": "INFRA_CLOUD", "name": "Infrastructure & Cloud Migration", "icon": "server",
     "description": "Data centre, network, cloud transition, hardware roll-outs.",
     "required": ["ITIL_CHANGE"], "recommended": ["ISO27001", "NIST_CSF", "SOC2"],
     "pmo_type": "PROJECT", "methodology": "Waterfall", "delivery": "INFRA",
     "ceremonies": ["CAB", "Cutover / bridge calls", "Vendor sync", "Readiness review"]},
    {"code": "DATA_AI", "name": "Data, Analytics & AI", "icon": "brain",
     "description": "Data platforms, BI, ML / GenAI solutions handling personal data.",
     "required": ["GDPR"], "recommended": ["DPDP", "ISO27001", "SOC2", "CCPA"],
     "pmo_type": "PROJECT", "methodology": "Agile", "delivery": "DEV",
     "ceremonies": ["Sprint review", "Model risk review", "Privacy review"]},
    {"code": "GOVERNMENT", "name": "Government & Public Sector", "icon": "building",
     "description": "Public-sector and federal systems.",
     "required": ["NIST_800_53"], "recommended": ["NIST_CSF", "WCAG", "ISO27001"],
     "pmo_type": "PROJECT", "methodology": "Waterfall", "delivery": "DEV",
     "ceremonies": ["Weekly status", "Authorisation board", "Steering committee"]},
    {"code": "RETAIL_ECOM", "name": "Retail & E-commerce", "icon": "shopping-cart",
     "description": "Storefronts, POS, loyalty and customer platforms.",
     "required": ["PCI_DSS", "OWASP"], "recommended": ["GDPR", "CCPA", "WCAG"],
     "pmo_type": "PROJECT", "methodology": "Agile", "delivery": "DEV",
     "ceremonies": ["Sprint review", "Release go / no-go", "CAB"]},
    {"code": "GENERAL", "name": "General Business Project", "icon": "briefcase",
     "description": "Process, change or internal initiatives without regulated data.",
     "required": [], "recommended": ["ISO9001"],
     "pmo_type": "PROJECT", "methodology": "Hybrid", "delivery": "BUSINESS",
     "ceremonies": ["Weekly status", "Steering committee"]},
]


def project_type(code: str) -> dict:
    return next((t for t in PROJECT_TYPES if t["code"] == code), PROJECT_TYPES[-1])
