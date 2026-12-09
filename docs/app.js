/* Interactive ISPE 7-Question SIA & (A+B)*(C+D) Risk Calculator */

const SIA_QUESTIONS = [
  {
    id: 1,
    question: "Does the system have direct contact with the API/product or a product-contact surface (e.g., glass-lined vessel interior, dip pipes, PTFE flush bottom valve)?",
    rule: "Q1–Q6 = Yes → Direct Impact",
    rationale: "API synthesis reaction occurs directly inside the DIN 28063 / ISO 28721 glass-lined vessel.",
    presetYes: true
  },
  {
    id: 2,
    question: "Does the system provide an excipient, or produce/deliver a raw material, ingredient, or process solvent directly into the product?",
    rule: "Q1–Q6 = Yes → Direct Impact",
    rationale: "Overhead charge vessels and process manifolds feed starting materials and solvents directly into the reactor.",
    presetYes: true
  },
  {
    id: 3,
    question: "Is the system used directly in cleaning, sanitizing, or sterilizing product-contact equipment (e.g., dedicated CIP skid or clean steam generator)?",
    rule: "Q1–Q6 = Yes → Direct Impact",
    rationale: "Typically cleaned via solvent reflux/boil-out or external CIP skid rather than acting as a CIP utility generator.",
    presetYes: false
  },
  {
    id: 4,
    question: "Does the system preserve critical product status (e.g., nitrogen blanketing/inerting for air- or moisture-sensitive API intermediates)?",
    rule: "Q1–Q6 = Yes → Direct Impact",
    rationale: "N2 blanketing and micro-pressure regulation prevent oxidation and solvent vapor ignition.",
    presetYes: true
  },
  {
    id: 5,
    question: "Does the system produce electronic or hardcopy data used to accept or reject product (e.g., CPP temperature/agitation batch trends, alarms, 21 CFR Part 11 audit trails)?",
    rule: "Q1–Q6 = Yes → Direct Impact",
    rationale: "SCADA/HMI archives Critical Process Parameter (CPP) trends and alarms reviewed by QA for batch release.",
    presetYes: true
  },
  {
    id: 6,
    question: "Is the system (or does it contain) a computerized process control system (PLC/SCADA) affecting product quality without independent verification?",
    rule: "Q1–Q6 = Yes → Direct Impact",
    rationale: "Automated PLC controls multi-utility jacket switching (Steam/CW/CHW/Brine), |IT − OT| ≤ 80°C thermal shock clamps, and VFD agitation.",
    presetYes: true
  },
  {
    id: 7,
    question: "If Q1–Q6 are ALL 'No': Does the system support a Direct Impact system without directly impacting product quality (e.g., non-contact plant chilled water header)?",
    rule: "Q1–Q6 = No & Q7 = Yes → Indirect Impact",
    rationale: "Evaluated only when all six Direct Impact criteria above are answered 'No'.",
    presetYes: false
  }
];

const RISK_FACTORS = [
  {
    key: "A",
    title: "Quality Impact",
    preset: 3,
    rationale: "Direct API contact; thermal runaway or glass-lining enamel spalling directly compromises API purity & batch safety.",
    options: [
      { score: 0, label: "0 — No cGMP impact" },
      { score: 1, label: "1 — Indirect / minimal cGMP effect" },
      { score: 2, label: "2 — Directly supports cGMP; failure affects yield/quality" },
      { score: 3, label: "3 — Direct API contact / essential cGMP step; batch loss or audit risk" }
    ]
  },
  {
    key: "B",
    title: "Quality Risk Management (Detectability)",
    preset: 2,
    rationale: "PLC/SCADA alarms, dual RTDs, and ΔT interlocks detect thermal excursions prior to catastrophic loss.",
    options: [
      { score: 0, label: "0 — No risk control needed" },
      { score: 1, label: "1 — Failure detected immediately before any GMP impact" },
      { score: 2, label: "2 — Automated alarms / SOPs detect excursion prior to major loss" },
      { score: 3, label: "3 — Failure could go undetected & propagate to downstream batches" }
    ]
  },
  {
    key: "C",
    title: "Technology Risk (System Sophistication)",
    preset: 2,
    rationale: "Multi-utility staged thermal control loop (Steam / CW / CHW / −25°C Brine) with PLC/SCADA & VFD interlocks.",
    options: [
      { score: 0, label: "0 — Very simple static equipment; minimal failure chance" },
      { score: 1, label: "1 — Standard rugged technology; low failure rate" },
      { score: 2, label: "2 — Moderately complex automated controls / multi-utility loop" },
      { score: 3, label: "3 — Novel / highly complex custom PLC sequences & tight tolerances" }
    ]
  },
  {
    key: "D",
    title: "Technology Risk Mgmt (Maintainability)",
    preset: 2,
    rationale: "Requires trained API technicians and specialized spares (glass-lined parts, PTFE flush valves, double mechanical seals).",
    options: [
      { score: 0, label: "0 — Easily repairable with zero GMP impact" },
      { score: 1, label: "1 — Minimal training; standard off-the-shelf spares" },
      { score: 2, label: "2 — Trained technicians required; specialized spares stocked" },
      { score: 3, label: "3 — Highly specialized OEM support; long-lead custom vessel/seal parts" }
    ]
  }
];

const state = {
  sia: {},
  factors: {}
};

function loadPreset(useReactorPreset = true) {
  SIA_QUESTIONS.forEach((q) => {
    state.sia[q.id] = useReactorPreset ? q.presetYes : false;
  });
  RISK_FACTORS.forEach((f) => {
    state.factors[f.key] = useReactorPreset ? f.preset : 0;
  });
  renderSiaQuestions();
  renderRiskFactors();
  updateResults();
}

function renderSiaQuestions() {
  const container = document.getElementById("sia-questions");
  const anyDirectYes = [1, 2, 3, 4, 5, 6].some((id) => state.sia[id] === true);

  container.innerHTML = SIA_QUESTIONS.map((q) => {
    const isYes = state.sia[q.id] === true;
    const isQ7Muted = q.id === 7 && anyDirectYes;
    return `
      <div class="sia-row ${isYes ? "active-yes" : ""} ${isQ7Muted ? "disabled-q7" : ""}">
        <div class="q-num">Q${q.id}</div>
        <div class="q-body">
          <div class="q-text">${q.question}</div>
          <div class="q-note"><strong>Rule:</strong> ${q.rule} &bull; <em>Example:</em> ${q.rationale}</div>
        </div>
        <div class="toggle-group" role="group" aria-label="Question ${q.id}">
          <button type="button" class="toggle-btn ${isYes ? "selected-yes" : ""}" data-qid="${q.id}" data-val="yes">YES</button>
          <button type="button" class="toggle-btn ${!isYes ? "selected-no" : ""}" data-qid="${q.id}" data-val="no">NO</button>
        </div>
      </div>
    `;
  }).join("");

  container.querySelectorAll(".toggle-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const qid = Number(btn.getAttribute("data-qid"));
      const val = btn.getAttribute("data-val") === "yes";
      state.sia[qid] = val;
      renderSiaQuestions();
      updateResults();
    });
  });
}

function renderRiskFactors() {
  const container = document.getElementById("risk-factors");
  container.innerHTML = RISK_FACTORS.map((f) => {
    const selected = state.factors[f.key];
    const optsHtml = f.options
      .map(
        (o) =>
          `<option value="${o.score}" ${o.score === selected ? "selected" : ""}>${o.label}</option>`
      )
      .join("");
    return `
      <div class="factor-card">
        <div>
          <div class="factor-head">
            <div class="factor-letter">${f.key}</div>
            <div class="factor-title">${f.title}</div>
          </div>
          <select class="factor-select" data-factor="${f.key}" aria-label="Factor ${f.key} ${f.title}">
            ${optsHtml}
          </select>
        </div>
        <div class="factor-rationale">${f.rationale}</div>
      </div>
    `;
  }).join("");

  container.querySelectorAll(".factor-select").forEach((sel) => {
    sel.addEventListener("change", () => {
      const key = sel.getAttribute("data-factor");
      state.factors[key] = Number(sel.value);
      updateResults();
    });
  });
}

function updateResults() {
  const directTriggers = [1, 2, 3, 4, 5, 6].filter((id) => state.sia[id] === true);
  let siaClass = "No Impact";
  let siaBadge = "badge-none";
  let siaRuleText = "Q1–Q7 all 'No' → Standard GEP Installation & Maintenance Only.";

  if (directTriggers.length > 0) {
    siaClass = "Direct Impact";
    siaBadge = "badge-direct";
    siaRuleText = `Triggered by ${directTriggers.map((n) => "Q" + n).join(", ")} → Full GMP Qualification Required (URS, SIA/CCA, DS/FS, DQ, IQ, OQ).`;
  } else if (state.sia[7] === true) {
    siaClass = "Indirect Impact";
    siaBadge = "badge-indirect";
    siaRuleText = "Q1–Q6 = 'No' & Q7 = 'Yes' → GEP Commissioning / Enhanced Commissioning Required.";
  }

  const A = state.factors.A || 0;
  const B = state.factors.B || 0;
  const C = state.factors.C || 0;
  const D = state.factors.D || 0;
  const score = (A + B) * (C + D);

  let riskTier = "No / Minimal Risk";
  let qualScope = "GEP Commissioning Only";
  let scoreBadge = "badge-none";
  let activeMatrixRow = "row-0";

  if (score >= 7) {
    riskTier = "High Risk (Critical GMP System)";
    qualScope = "Full V-Model: URS + SIA/CCA + DS/FS + DQ + IQ + OQ (+ PV)";
    scoreBadge = "badge-critical";
    activeMatrixRow = "row-7";
  } else if (score >= 4) {
    riskTier = "Medium Risk (Major Impact)";
    qualScope = "DQ + FAT/SAT + IQ + OQ";
    scoreBadge = "badge-major";
    activeMatrixRow = "row-4";
  } else if (score >= 1) {
    riskTier = "Low Risk (Minor Impact)";
    qualScope = "Enhanced Commissioning + FAT/SAT + IQ";
    scoreBadge = "badge-minor";
    activeMatrixRow = "row-1";
  }

  const siaBox = document.getElementById("res-sia-box");
  siaBox.className = `result-box ${siaBadge}`;
  document.getElementById("res-sia-val").textContent = siaClass;
  document.getElementById("res-sia-sub").textContent = siaRuleText;

  const scoreBox = document.getElementById("res-score-box");
  scoreBox.className = `result-box ${scoreBadge}`;
  document.getElementById("res-score-val").textContent = `${score} / 36`;
  document.getElementById("res-score-sub").textContent = `Formula: (${A} + ${B}) × (${C} + ${D}) = ${A + B} × ${C + D} = ${score} — ${riskTier}`;

  const scopeBox = document.getElementById("res-scope-box");
  scopeBox.className = `result-box ${scoreBadge}`;
  document.getElementById("res-scope-val").textContent = qualScope;
  document.getElementById("res-scope-sub").textContent =
    siaClass === "Direct Impact" || score >= 7
      ? "Audit expectation: End-to-end Requirements Traceability Matrix (RTM) + 21 CFR Part 11 data integrity verification."
      : "Maintain engineering commissioning records under site Good Engineering Practice (GEP) & change control.";

  ["row-0", "row-1", "row-4", "row-7"].forEach((rid) => {
    const row = document.getElementById(rid);
    if (row) {
      row.classList.toggle("selected-row", rid === activeMatrixRow);
    }
  });

  const ctaDynamic = document.getElementById("cta-dynamic-note");
  if (ctaDynamic) {
    ctaDynamic.textContent = `Your assessment (${siaClass}, Score ${score}/36) prescribes "${qualScope}". Don't draft 150+ pages of protocols from scratch:`;
  }
}

async function loadCtaConfig() {
  try {
    const resp = await fetch("./config.json", { cache: "no-store" });
    if (!resp.ok) return;
    const cfg = await resp.json();

    const freeBtn = document.getElementById("cta-free-btn");
    const proBtn = document.getElementById("cta-pro-btn");
    if (freeBtn && cfg.freeCheatSheetUrl) {
      freeBtn.href = cfg.freeCheatSheetUrl;
    }
    if (proBtn && cfg.fullSuiteUrl) {
      proBtn.href = cfg.fullSuiteUrl;
    }
    if (cfg.standardPriceUsd) {
      const stdPriceEl = document.getElementById("std-price-display");
      if (stdPriceEl) stdPriceEl.textContent = `$${cfg.standardPriceUsd}`;
    }
    if (cfg.consultantPriceUsd) {
      const consPriceEl = document.getElementById("cons-price-display");
      if (consPriceEl) consPriceEl.textContent = `$${cfg.consultantPriceUsd}`;
    }
  } catch (err) {
    console.warn("Could not load config.json:", err);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  loadPreset(true);
  loadCtaConfig();

  document.getElementById("btn-load-preset").addEventListener("click", () => loadPreset(true));
  document.getElementById("btn-reset-zero").addEventListener("click", () => loadPreset(false));
  document.getElementById("btn-print").addEventListener("click", () => window.print());
});
