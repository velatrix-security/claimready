export interface ScrubFinding {
  finding_id: string;
  claim_id: string;
  patient_token: string;
  payer_name: string;
  payer_class: string;
  rule_id: string;
  category: string;
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | string;
  predicted_carc: string;
  title: string;
  description: string;
  recommended_fix: string;
  at_risk_amount: number;
  cpt_codes: string[];
  icd10_codes: string[];
  modifiers: string[];
  suppressed_by_exception?: string | null;
}

export interface DenialRecoveryItem {
  recovery_id: string;
  claim_id: string;
  patient_token: string;
  payer_name: string;
  payer_class: string;
  service_date: string;
  denial_date: string;
  carc_code: string;
  rarc_code: string;
  category: string;
  bucket: "RECOVERABLE" | "PARTIALLY_RECOVERABLE" | "NON_RECOVERABLE" | string;
  billed_amount: number;
  denied_amount: number;
  recovery_probability: number;
  expected_recoverable_amount: number;
  appeal_deadline: string;
  days_remaining_to_appeal: number;
  urgency: string;
  root_cause: string;
  recommended_action: string;
  appeal_template_id: string;
  regulatory_citations: string[];
  cpt_codes: string[];
  icd10_codes: string[];
}

export interface RoadmapWave {
  wave: number;
  name: string;
  focus: string;
  target_categories: string[];
  claim_count: number;
  revenue_impact_usd: number;
  estimated_effort: string;
  actions: string[];
}

export interface RcmSummary {
  total_claims: number;
  pre_submission_claims: number;
  clean_pre_submission_claims: number;
  flagged_pre_submission_claims: number;
  clean_claim_rate_pct: number;
  denied_claims: number;
  recoverable_denials: number;
  non_recoverable_denials: number;
  total_billed_amount: number;
  at_risk_pre_submission_amount: number;
  total_denied_amount: number;
  expected_recoverable_amount: number;
  non_recoverable_writeoff_amount: number;
  estimated_days_in_ar_reduction: number;
  rework_cost_saved_usd: number;
  projected_annual_net_benefit_usd: number;
  phi_safe_mode: boolean;
  active_exceptions_applied: number;
  expired_exceptions_count: number;
  severity_counts: Record<string, number>;
  carc_breakdown: Record<
    string,
    { count: number; denied_amount: number; expected_recoverable: number; category: string }
  >;
  payer_breakdown: Record<
    string,
    {
      total_claims: number;
      billed_amount: number;
      pre_sub_flagged: number;
      denied_claims: number;
      expected_recoverable: number;
    }
  >;
}

export interface RcmAssessment {
  assessment_id: string;
  practice_name: string;
  generated_at: string;
  reference_date: string;
  catalog_id: string;
  input_source: string;
  phi_safe_mode: boolean;
  summary: RcmSummary;
  scrub_findings: ScrubFinding[];
  denial_recovery_queue: DenialRecoveryItem[];
  roadmap: RoadmapWave[];
}

export interface AppealPlaybook {
  carc: string;
  title: string;
  recoverable: boolean;
  recoveryRate: string;
  citations: string[];
  attachments: string[];
  guidance: string;
}

export const APPEAL_PLAYBOOKS: AppealPlaybook[] = [
  {
    carc: "CO-4",
    title: "Modifier Substantiation (Modifier 25 / 59 / X{E,S,P,U})",
    recoverable: true,
    recoveryRate: "88%",
    citations: ["CMS NCCI Policy Manual Ch. 1", "CPT Assistant Modifier 25 Guidelines", "ERISA 29 CFR 2560.503-1"],
    attachments: ["Signed encounter note", "Corrected 837P (Frequency Code 7)", "Original 835 ERA"],
    guidance: "Verify separately identifiable E/M or distinct procedural service in chart, append validated modifier, and submit corrected claim.",
  },
  {
    carc: "CO-11 / CO-50",
    title: "Medical Necessity & CMS LCD/NCD Alignment",
    recoverable: true,
    recoveryRate: "72% - 82%",
    citations: ["Social Security Act Sec. 1862(a)(1)(A)", "42 CFR 405.940", "ERISA 29 CFR 2560.503-1(h)"],
    attachments: ["Signed progress notes", "Lab/imaging/diagnostic results", "Highlighted CMS LCD/NCD excerpt"],
    guidance: "Align ICD-10 diagnosis pointers with covered clinical criteria and file a Level 1 clinical appeal with supporting notes.",
  },
  {
    carc: "CO-16",
    title: "Front-End Missing Information / Unprocessable Claim",
    recoverable: true,
    recoveryRate: "92%",
    citations: ["HIPAA 45 CFR Part 162", "CMS Claims Processing Manual Ch. 1"],
    attachments: ["Corrected 837P/837D with valid 10-digit NPI", "RARC-referenced clinical attachment"],
    guidance: "Resolve missing NPI, taxonomy, or subscriber data identified by RARC MA130/N382 and resubmit clean claim.",
  },
  {
    carc: "CO-97",
    title: "NCCI PTP Bundling Override (Indicator 1 Distinct Service)",
    recoverable: true,
    recoveryRate: "78%",
    citations: ["CMS NCCI Policy Manual Ch. 1 Sec. E", "42 CFR 405.940"],
    attachments: ["Operative or procedure report", "Corrected claim with XS/XE/XP/XU/59 modifier", "Original 835 ERA"],
    guidance: "Confirm NCCI modifier indicator is 1 (never override indicator 0), document separate site/encounter, and appeal.",
  },
  {
    carc: "OA-23",
    title: "Secondary Payer Coordination of Benefits (Primary EOB)",
    recoverable: true,
    recoveryRate: "65%",
    citations: ["HIPAA 45 CFR 162.1102", "NAIC COB Model Regulation"],
    attachments: ["Primary payer 835 ERA / EOB", "Secondary 837 with populated SVD/CAS loops"],
    guidance: "Attach complete primary EOB showing contractual adjustments and patient responsibility, then resubmit secondary claim.",
  },
  {
    carc: "CO-29 / CO-18 / PR-1",
    title: "Timely Filing Proof, Duplicate Triage, and Patient Deductible",
    recoverable: false,
    recoveryRate: "0% - 25%",
    citations: ["42 CFR 424.44 (Timely Filing)", "CMS Claims Processing Manual Ch. 1"],
    attachments: ["Clearinghouse 277CA acceptance timestamp (CO-29 only)", "Time-stamped notes (CO-18 distinct repeat only)"],
    guidance: "Never appeal PR-1 deductible to payer (route to secondary/patient). Only appeal CO-29 with 277CA proof.",
  },
];

export const DEMO_ASSESSMENT: RcmAssessment = {
  assessment_id: "CR-DEMO-20260115",
  practice_name: "Summit Multi-Specialty & Dental Group (Demo)",
  generated_at: "2026-01-15T14:30:00Z",
  reference_date: "2026-01-15",
  catalog_id: "claimready-rcm-kb-2026.1",
  input_source: "synthetic-demo-batch",
  phi_safe_mode: true,
  summary: {
    total_claims: 20,
    pre_submission_claims: 11,
    clean_pre_submission_claims: 5,
    flagged_pre_submission_claims: 6,
    clean_claim_rate_pct: 45.45,
    denied_claims: 9,
    recoverable_denials: 8,
    non_recoverable_denials: 1,
    total_billed_amount: 25235.0,
    at_risk_pre_submission_amount: 9215.0,
    total_denied_amount: 11525.0,
    expected_recoverable_amount: 8052.1,
    non_recoverable_writeoff_amount: 165.0,
    estimated_days_in_ar_reduction: 15.4,
    rework_cost_saved_usd: 406.0,
    projected_annual_net_benefit_usd: 173374.2,
    phi_safe_mode: true,
    active_exceptions_applied: 0,
    expired_exceptions_count: 0,
    severity_counts: { CRITICAL: 5, HIGH: 4, MEDIUM: 0, LOW: 0 },
    carc_breakdown: {
      "CO-4": { count: 1, denied_amount: 540.0, expected_recoverable: 475.2, category: "CODING_MODIFIER" },
      "CO-11": { count: 1, denied_amount: 790.0, expected_recoverable: 647.8, category: "MEDICAL_NECESSITY_CODING" },
      "CO-16": { count: 1, denied_amount: 2600.0, expected_recoverable: 2392.0, category: "FRONT_END_SCRUB" },
      "CO-18": { count: 1, denied_amount: 210.0, expected_recoverable: 31.5, category: "DUPLICATE_SUBMISSION" },
      "CO-29": { count: 1, denied_amount: 1320.0, expected_recoverable: 330.0, category: "TIMELY_FILING" },
      "CO-50": { count: 1, denied_amount: 3450.0, expected_recoverable: 2484.0, category: "MEDICAL_NECESSITY" },
      "CO-97": { count: 1, denied_amount: 1470.0, expected_recoverable: 1146.6, category: "NCCI_BUNDLING" },
      "OA-23": { count: 1, denied_amount: 980.0, expected_recoverable: 637.0, category: "COORDINATION_OF_BENEFITS" },
      "PR-1": { count: 1, denied_amount: 165.0, expected_recoverable: 0.0, category: "PATIENT_RESPONSIBILITY" },
    },
    payer_breakdown: {
      "UnitedHealthcare Commercial": { total_claims: 4, billed_amount: 7040.0, pre_sub_flagged: 1, denied_claims: 2, expected_recoverable: 506.7 },
      "Medicare Advantage (Humana)": { total_claims: 1, billed_amount: 3450.0, pre_sub_flagged: 0, denied_claims: 1, expected_recoverable: 2484.0 },
      "BlueCross BlueShield Commercial": { total_claims: 3, billed_amount: 4160.0, pre_sub_flagged: 1, denied_claims: 1, expected_recoverable: 1146.6 },
      "State Medicaid Managed Care": { total_claims: 1, billed_amount: 2600.0, pre_sub_flagged: 0, denied_claims: 1, expected_recoverable: 2392.0 },
      "Delta Dental Premier": { total_claims: 2, billed_amount: 2830.0, pre_sub_flagged: 1, denied_claims: 0, expected_recoverable: 0.0 },
      "Aetna Commercial PPO": { total_claims: 4, billed_amount: 2990.0, pre_sub_flagged: 2, denied_claims: 1, expected_recoverable: 330.0 },
      "Medicare Part B (MAC J15)": { total_claims: 3, billed_amount: 1120.0, pre_sub_flagged: 1, denied_claims: 1, expected_recoverable: 647.8 },
    },
  },
  scrub_findings: [
    {
      finding_id: "SCRUB-0001",
      claim_id: "CLM-2001",
      patient_token: "PHI-HASH-7A9C12E4B011",
      payer_name: "UnitedHealthcare Commercial",
      payer_class: "Commercial",
      rule_id: "NCCI-001",
      category: "NCCI_BUNDLING",
      severity: "CRITICAL",
      predicted_carc: "CO-97",
      title: "NCCI PTP Mutually Exclusive Edit (29881 + 29877, Indicator 0)",
      description: "Knee arthroscopy meniscectomy (29881) includes chondroplasty (29877); modifier override not permitted (indicator 0).",
      recommended_fix: "Remove bundled Column 2 code 29877; modifier override is not permitted.",
      at_risk_amount: 4650.0,
      cpt_codes: ["29881", "29877"],
      icd10_codes: ["M23.211"],
      modifiers: [],
    },
    {
      finding_id: "SCRUB-0002",
      claim_id: "CLM-2001",
      patient_token: "PHI-HASH-7A9C12E4B011",
      payer_name: "UnitedHealthcare Commercial",
      payer_class: "Commercial",
      rule_id: "PA-29881",
      category: "PRIOR_AUTHORIZATION",
      severity: "CRITICAL",
      predicted_carc: "CO-50",
      title: "Missing Prior Authorization number for CPT 29881 (Commercial)",
      description: "CPT 29881 (Knee arthroscopy with meniscectomy) requires prior authorization for Commercial plans.",
      recommended_fix: "Obtain and enter approved prior authorization number in Loop 2300 REF*G1 before submission.",
      at_risk_amount: 4650.0,
      cpt_codes: ["29881", "29877"],
      icd10_codes: ["M23.211"],
      modifiers: [],
    },
    {
      finding_id: "SCRUB-0003",
      claim_id: "CLM-2002",
      patient_token: "PHI-HASH-3E8D44F1C902",
      payer_name: "Aetna Commercial PPO",
      payer_class: "Commercial",
      rule_id: "MOD-25-001",
      category: "CODING_MODIFIER",
      severity: "HIGH",
      predicted_carc: "CO-4",
      title: "Missing Modifier 25 on E/M billed with same-day minor procedure",
      description: "E/M code 99214 billed alongside minor procedure 20610 without Modifier 25.",
      recommended_fix: "Confirm separately identifiable E/M documentation and append Modifier 25.",
      at_risk_amount: 495.0,
      cpt_codes: ["99214", "20610"],
      icd10_codes: ["M17.12"],
      modifiers: [],
    },
    {
      finding_id: "SCRUB-0004",
      claim_id: "CLM-2003",
      patient_token: "PHI-HASH-9B2A71C5D308",
      payer_name: "Medicare Part B (MAC J15)",
      payer_class: "Medicare",
      rule_id: "MEDNEC-003",
      category: "MEDICAL_NECESSITY",
      severity: "HIGH",
      predicted_carc: "CO-11",
      title: "CPT 82306 lacks LCD/NCD-supported ICD-10 diagnosis",
      description: "Submitted ICD-10 Z00.00 does not match CMS LCD L34658 covered prefixes (E55, M80, M81, N18, K90, E21).",
      recommended_fix: "Query provider documentation for covered diagnosis or obtain signed ABN.",
      at_risk_amount: 145.0,
      cpt_codes: ["82306"],
      icd10_codes: ["Z00.00"],
      modifiers: [],
    },
    {
      finding_id: "SCRUB-0005",
      claim_id: "CLM-2004",
      patient_token: "PHI-HASH-4C1F88A0E512",
      payer_name: "BlueCross BlueShield Commercial",
      payer_class: "Commercial",
      rule_id: "TF-EXPIRED-001",
      category: "TIMELY_FILING",
      severity: "CRITICAL",
      predicted_carc: "CO-29",
      title: "Timely filing window exceeded (96 days vs 90-day Commercial limit)",
      description: "DOS exceeds 90-day Commercial timely filing contract limit.",
      recommended_fix: "Attach 277CA proof of prior timely submission or escalate for timely-filing review.",
      at_risk_amount: 1850.0,
      cpt_codes: ["70553"],
      icd10_codes: ["R51.9"],
      modifiers: [],
    },
    {
      finding_id: "SCRUB-0006",
      claim_id: "CLM-2005",
      patient_token: "PHI-HASH-6D4E99B2F704",
      payer_name: "Delta Dental Premier",
      payer_class: "Commercial",
      rule_id: "SCRUB-NPI-001",
      category: "FRONT_END_SCRUB",
      severity: "CRITICAL",
      predicted_carc: "CO-16",
      title: "Missing or invalid 10-digit rendering Provider NPI",
      description: "Provider NPI 'BADNPI' fails 10-digit validation; clearinghouse/payer will reject under CO-16.",
      recommended_fix: "Populate valid 10-digit NPI from NPPES before claim transmission.",
      at_risk_amount: 1580.0,
      cpt_codes: ["D2740", "D2950"],
      icd10_codes: ["K02.52"],
      modifiers: [],
    },
  ],
  denial_recovery_queue: [
    {
      recovery_id: "DEN-0002",
      claim_id: "CLM-3002",
      patient_token: "PHI-HASH-2A1B3C4D5E6F",
      payer_name: "Medicare Advantage (Humana)",
      payer_class: "Medicare Advantage",
      service_date: "2025-11-04",
      denial_date: "2025-11-28",
      carc_code: "CO-50",
      rarc_code: "N386",
      category: "MEDICAL_NECESSITY",
      bucket: "RECOVERABLE",
      billed_amount: 3450.0,
      denied_amount: 3450.0,
      recovery_probability: 0.72,
      expected_recoverable_amount: 2484.0,
      appeal_deadline: "2026-01-27",
      days_remaining_to_appeal: 12,
      urgency: "IMMEDIATE",
      root_cause: "Payer medical policy or LCD/NCD criteria not demonstrated in submitted claim.",
      recommended_action: "Compile signed clinical progress notes and LCD citations for Level 1 appeal.",
      appeal_template_id: "APPEAL-MEDICAL-NECESSITY",
      regulatory_citations: ["Social Security Act Sec. 1862(a)(1)(A)", "42 CFR 422.582"],
      cpt_codes: ["96413"],
      icd10_codes: ["M06.9"],
    },
    {
      recovery_id: "DEN-0004",
      claim_id: "CLM-3004",
      patient_token: "PHI-HASH-8F7E6D5C4B3A",
      payer_name: "State Medicaid Managed Care",
      payer_class: "Medicaid",
      service_date: "2025-10-17",
      denial_date: "2025-10-31",
      carc_code: "CO-16",
      rarc_code: "MA130",
      category: "FRONT_END_SCRUB",
      bucket: "RECOVERABLE",
      billed_amount: 2600.0,
      denied_amount: 2600.0,
      recovery_probability: 0.92,
      expected_recoverable_amount: 2392.0,
      appeal_deadline: "2026-01-29",
      days_remaining_to_appeal: 14,
      urgency: "IMMEDIATE",
      root_cause: "Missing rendering NPI or required radiographic attachment.",
      recommended_action: "Supply missing demographic/NPI data and resubmit clean 837D.",
      appeal_template_id: "APPEAL-MISSING-INFO",
      regulatory_citations: ["HIPAA 45 CFR Part 162"],
      cpt_codes: ["D6010"],
      icd10_codes: ["K08.109"],
    },
    {
      recovery_id: "DEN-0001",
      claim_id: "CLM-3001",
      patient_token: "PHI-HASH-5C4B3A291807",
      payer_name: "UnitedHealthcare Commercial",
      payer_class: "Commercial",
      service_date: "2025-07-14",
      denial_date: "2025-07-31",
      carc_code: "CO-4",
      rarc_code: "M76",
      category: "CODING_MODIFIER",
      bucket: "RECOVERABLE",
      billed_amount: 540.0,
      denied_amount: 540.0,
      recovery_probability: 0.88,
      expected_recoverable_amount: 475.2,
      appeal_deadline: "2026-01-27",
      days_remaining_to_appeal: 12,
      urgency: "IMMEDIATE",
      root_cause: "Missing Modifier 25 on E/M billed with minor dermatology procedure.",
      recommended_action: "Append Modifier 25 after verifying separate E/M note and submit corrected claim.",
      appeal_template_id: "APPEAL-MODIFIER-CORRECTION",
      regulatory_citations: ["CMS NCCI Policy Manual Ch. 1", "ERISA 29 CFR 2560.503-1"],
      cpt_codes: ["99214", "17000"],
      icd10_codes: ["L57.0"],
    },
    {
      recovery_id: "DEN-0003",
      claim_id: "CLM-3003",
      patient_token: "PHI-HASH-112233445566",
      payer_name: "BlueCross BlueShield Commercial",
      payer_class: "Commercial",
      service_date: "2025-11-11",
      denial_date: "2025-12-04",
      carc_code: "CO-97",
      rarc_code: "M15",
      category: "NCCI_BUNDLING",
      bucket: "RECOVERABLE",
      billed_amount: 1890.0,
      denied_amount: 1470.0,
      recovery_probability: 0.78,
      expected_recoverable_amount: 1146.6,
      appeal_deadline: "2026-06-02",
      days_remaining_to_appeal: 138,
      urgency: "STANDARD",
      root_cause: "NCCI PTP edit (45385 + 45380) triggered without distinct site modifier XS/59.",
      recommended_action: "Attach colonoscopy report confirming distinct lesion biopsy and append Modifier XS.",
      appeal_template_id: "APPEAL-NCCI-UNBUNDLING",
      regulatory_citations: ["CMS NCCI Policy Manual Ch. 1 Sec. E"],
      cpt_codes: ["45385", "45380"],
      icd10_codes: ["K63.5"],
    },
    {
      recovery_id: "DEN-0007",
      claim_id: "CLM-3007",
      patient_token: "PHI-HASH-998877665544",
      payer_name: "Cigna Commercial",
      payer_class: "Commercial",
      service_date: "2025-12-06",
      denial_date: "2025-12-26",
      carc_code: "PR-1",
      rarc_code: "",
      category: "PATIENT_RESPONSIBILITY",
      bucket: "NON_RECOVERABLE",
      billed_amount: 165.0,
      denied_amount: 165.0,
      recovery_probability: 0.0,
      expected_recoverable_amount: 0.0,
      appeal_deadline: "2026-06-24",
      days_remaining_to_appeal: 160,
      urgency: "NON_APPEALABLE",
      root_cause: "Valid payer adjudication assigning allowed amount to patient annual deductible.",
      recommended_action: "Do not appeal to payer. Route to secondary COB or patient statement.",
      appeal_template_id: "NONE-PATIENT-BILLING",
      regulatory_citations: ["Plan Benefit Design"],
      cpt_codes: ["99213"],
      icd10_codes: ["J06.9"],
    },
  ],
  roadmap: [
    {
      wave: 1,
      name: "Wave 1: Immediate Revenue Recovery & Timely-Filing Triage",
      focus: "Submit expiring high-dollar appeals and correct timely-filing / front-end rejects before statutory cutoff.",
      target_categories: ["TIMELY_FILING", "FRONT_END_SCRUB", "IMMEDIATE_APPEALS"],
      claim_count: 6,
      revenue_impact_usd: 8781.2,
      estimated_effort: "Low (Zero EHR downtime; immediate billing queue action)",
      actions: [
        "Transmit Level 1 appeal packets for denials with <= 15 days remaining.",
        "Correct invalid NPI and hold duplicate claims prior to clearinghouse upload.",
      ],
    },
    {
      wave: 2,
      name: "Wave 2: NCCI Bundling & Modifier Automation (CO-4 / CO-97)",
      focus: "Eliminate preventable coding rejections through automated NCCI PTP and Modifier 25/59/X{E,S,P,U} rules.",
      target_categories: ["NCCI_BUNDLING", "CODING_MODIFIER"],
      claim_count: 4,
      revenue_impact_usd: 6291.6,
      estimated_effort: "Medium (Coder workflow alignment & EHR charge-capture edits)",
      actions: [
        "Enforce NCCI Indicator 0 vs 1 rules before claim lock.",
        "Automate Modifier 25 verification on same-day E/M + minor procedure encounters.",
      ],
    },
    {
      wave: 3,
      name: "Wave 3: Medical Necessity & Prior Authorization Gatekeeping (CO-11 / CO-50)",
      focus: "Embed CPT-to-ICD-10 LCD/NCD checks and prior-authorization verification at scheduling and order entry.",
      target_categories: ["MEDICAL_NECESSITY", "PRIOR_AUTHORIZATION"],
      claim_count: 4,
      revenue_impact_usd: 6645.0,
      estimated_effort: "Medium-High (Provider documentation templates & front-desk PA verification)",
      actions: [
        "Require verified prior authorization numbers on MRI, CT, infusions, surgeries, and dental crowns/implants.",
        "Validate ICD-10 diagnosis coverage against CMS LCD/NCD before submission.",
      ],
    },
    {
      wave: 4,
      name: "Wave 4: Continuous Payer Intelligence & Contract Exception Governance",
      focus: "Track payer-specific denial trends, audit payer-contract exceptions, and sustain > 95% Clean Claim Rate.",
      target_categories: ["COORDINATION_OF_BENEFITS", "GOVERNANCE"],
      claim_count: 2,
      revenue_impact_usd: 637.0,
      estimated_effort: "Ongoing (Monthly diff tracking & payer contract review)",
      actions: [
        "Run weekly ClaimReady diff comparisons across clearinghouse batches.",
        "Route PR-1 deductible balances immediately to secondary COB or patient statements.",
      ],
    },
  ],
};
