/* 2026 Corporate Naughty List Interactive Verdict Card Generator (Zero-Server Canvas PNG) */

const WORKPLACE_SINS = [
  {
    id: "email_meeting",
    category: "MEETING HELL",
    title: "Scheduled a 45-min 'Quick Sync' that could've been a 2-line email",
    charge: "Aggravated Calendar Trespassing & Unarmed Agenda-less Syncing",
    sentence: "Banned from sending Friday afternoon calendar invites until Q2 2027."
  },
  {
    id: "double_muted",
    category: "MEETING HELL",
    title: "Delivered a passionate 90-second speech while double-muted on Zoom",
    charge: "First-Degree Silent Monologuing & Lip-Reading Endangerment",
    sentence: "Must wear a physical 'CHECK YOUR MIC' sticky note on monitor bezel."
  },
  {
    id: "camera_off",
    category: "REMOTE WORK",
    title: "Claimed 'unstable Wi-Fi' for 11 months to keep camera off in hoodies",
    charge: " Premeditated Bandwidth Illusionism & Cozy Lounge-Wear Evasion",
    sentence: "Ordered to bring artisanal donuts to the next in-person team offsite."
  },
  {
    id: "mouse_jiggler",
    category: "REMOTE WORK",
    title: "Maintained a 9-hour green Slack dot while mysteriously unreachable",
    charge: "Grand-Master Status Spoofing & Phantom Presence Wizardry",
    sentence: "Assigned mandatory custody of the ugliest mug in the office kitchen."
  },
  {
    id: "per_last_email",
    category: "SLACK & EMAIL",
    title: "Weaponized 'Per my last email' and CC'd leadership for 'visibility'",
    charge: "Felony Passive-Aggressive Diplomacy with Intent to Escalate",
    sentence: "Required to end every email with three cheerful exclamation marks for a week."
  },
  {
    id: "hey_dm",
    category: "SLACK & EMAIL",
    title: "Sent a naked 'Hey [Name]' DM with zero context and vanished for 2 hours",
    charge: "Unprovoked Slack Anxiety Induction & Cliffhanger Messaging",
    sentence: "Must state the actual question in message #1 for all of fiscal year 2027."
  },
  {
    id: "typing_dots",
    category: "SLACK & EMAIL",
    title: "Triggered 'is typing...' for 12 straight minutes, then replied 'k.'",
    charge: "Psychological Suspense Warfare via Animated Ellipsis",
    sentence: "First gift opened in White Elephant is automatically open for steals."
  },
  {
    id: "reply_all",
    category: "SLACK & EMAIL",
    title: "Hit Reply-All to 800 coworkers just to say 'Thanks!'",
    charge: "Mass Inbox Congestion & Reckless Broadcast Enthusiasm",
    sentence: "Official designated coffee-brewer for Monday morning standups."
  },
  {
    id: "fridge_science",
    category: "BREAKROOM CRIME",
    title: "Left a Q2 Tupperware science experiment evolving behind the oat milk",
    charge: "Unlicensed Microbiological Research in Shared Refrigeration",
    sentence: "Must heroically wipe down the breakroom microwave handle once before New Year's."
  },
  {
    id: "coffee_drop",
    category: "BREAKROOM CRIME",
    title: "Left 3 milliliters of burnt coffee in the pot to avoid brewing a fresh one",
    charge: "Calculated Caffeine Abandonment & Plausible Deniability",
    sentence: "Owes one fresh round of pastries to the morning shift."
  },
  {
    id: "circle_back",
    category: "CORPORATE JARGON",
    title: "Punted every hard question with 'Let's circle back on this in Q1'",
    charge: "Olympic-Level Can-Kicking & Strategic Holiday Procrastination",
    sentence: "Officially pardoned until January 2nd upon eating two holiday cookies."
  },
  {
    id: "scope_creep",
    category: "CORPORATE JARGON",
    title: "Asked 'What if we reimagined everything?' 20 minutes before launch",
    charge: "11th-Hour Scope-Creep Sorcery & Blood-Pressure Elevation",
    sentence: "Restricted to 'Looks great, ship it!' approvals for the rest of December."
  }
];

const SAMPLE_NAMES = [
  "Brad from Product",
  "Sarah in Marketing",
  "Dave (Engineering)",
  "jessica.pm",
  "Kevin from Finance",
  "Alex in Ops"
];

let selectedIds = ["email_meeting", "hey_dm"];

function renderSinCheckboxes() {
  const grid = document.getElementById("sins-grid");
  grid.innerHTML = WORKPLACE_SINS.map((sin) => {
    const isChecked = selectedIds.includes(sin.id);
    return `
      <label class="sin-option ${isChecked ? "checked" : ""}" data-id="${sin.id}">
        <input type="checkbox" value="${sin.id}" ${isChecked ? "checked" : ""} />
        <div>
          <div class="sin-tag">${sin.category}</div>
          <div class="sin-title">${sin.title}</div>
        </div>
      </label>
    `;
  }).join("");

  grid.querySelectorAll("input[type='checkbox']").forEach((cb) => {
    cb.addEventListener("change", () => {
      const id = cb.value;
      if (cb.checked) {
        if (selectedIds.length >= 2) {
          selectedIds.shift();
        }
        if (!selectedIds.includes(id)) {
          selectedIds.push(id);
        }
      } else {
        if (selectedIds.length > 1) {
          selectedIds = selectedIds.filter((x) => x !== id);
        } else {
          cb.checked = true;
          return;
        }
      }
      renderSinCheckboxes();
      drawVerdictCanvas();
    });
  });
}

function wrapCanvasText(ctx, text, maxWidth) {
  const words = text.split(/\s+/);
  const lines = [];
  let current = "";
  for (const w of words) {
    const test = current ? `${current} ${w}` : w;
    if (ctx.measureText(test).width > maxWidth && current) {
      lines.push(current);
      current = w;
    } else {
      current = test;
    }
  }
  if (current) lines.push(current);
  return lines;
}

function drawDiamond(ctx, cx, cy, r, color) {
  ctx.save();
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.moveTo(cx, cy - r);
  ctx.lineTo(cx + r, cy);
  ctx.lineTo(cx, cy + r);
  ctx.lineTo(cx - r, cy);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

function drawVerdictCanvas() {
  const canvas = document.getElementById("verdict-canvas");
  const ctx = canvas.getContext("2d");
  const W = canvas.width;   // 1200
  const H = canvas.height;  // 780

  const nameRaw = (document.getElementById("accused-name").value || "").trim() || "Your Favorite Coworker";
  const witnessRaw = (document.getElementById("witness-name").value || "").trim() || "North Pole HR Compliance";
  const chosen = WORKPLACE_SINS.filter((s) => selectedIds.includes(s.id));
  const primary = chosen[0] || WORKPLACE_SINS[0];

  // Outer Deep Crimson border
  ctx.fillStyle = "#7B1113";
  ctx.fillRect(0, 0, W, H);

  // Inner Warm Ivory parchment
  const m = 34;
  ctx.fillStyle = "#FCF9F2";
  ctx.fillRect(m, m, W - 2 * m, H - 2 * m);

  // Art Deco Double Champagne Gold Frames
  ctx.strokeStyle = "#D4AF37";
  ctx.lineWidth = 4;
  ctx.strokeRect(16, 16, W - 32, H - 32);

  ctx.strokeStyle = "#D4AF37";
  ctx.lineWidth = 2.5;
  ctx.strokeRect(m + 12, m + 12, W - 2 * (m + 12), H - 2 * (m + 12));

  ctx.lineWidth = 1;
  ctx.strokeRect(m + 20, m + 20, W - 2 * (m + 20), H - 2 * (m + 20));

  // Corner Art Deco diamonds
  [
    [m + 12, m + 12],
    [W - m - 12, m + 12],
    [m + 12, H - m - 12],
    [W - m - 12, H - m - 12]
  ].forEach(([dx, dy]) => {
    drawDiamond(ctx, dx, dy, 10, "#D4AF37");
    drawDiamond(ctx, dx, dy, 5, "#0F3D2E");
  });

  // Top Forest Green Pill
  const pillW = 520;
  const pillH = 40;
  const pillX = (W - pillW) / 2;
  const pillY = 72;
  ctx.fillStyle = "#0F3D2E";
  ctx.beginPath();
  ctx.roundRect(pillX, pillY, pillW, pillH, 20);
  ctx.fill();
  ctx.strokeStyle = "#D4AF37";
  ctx.lineWidth = 2;
  ctx.stroke();

  ctx.fillStyle = "#F3DF9B";
  ctx.font = "bold 16px Arial, sans-serif";
  ctx.textAlign = "center";
  const caseNum = String((nameRaw.length * 137 + selectedIds.join("").length * 43) % 8999 + 1000);
  ctx.fillText(`NORTH POLE HR DEPARTMENT  •  CASE #NL-2026-${caseNum}`, W / 2, pillY + 26);

  // Main Headline
  ctx.fillStyle = "#7B1113";
  ctx.font = "bold 42px Georgia, serif";
  ctx.fillText("OFFICIAL NAUGHTY LIST VERDICT", W / 2, 166);

  // Accused Employee Name Banner
  ctx.fillStyle = "#5C6470";
  ctx.font = "italic 20px Georgia, serif";
  ctx.fillText("Be it known across all Slack channels & conference rooms that", W / 2, 204);

  ctx.fillStyle = "#0F3D2E";
  ctx.font = "bold 46px Georgia, serif";
  const displayName = nameRaw.slice(0, 34);
  ctx.fillText(displayName, W / 2, 262);

  // Gold underline under name
  ctx.strokeStyle = "#D4AF37";
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  ctx.moveTo(220, 278);
  ctx.lineTo(W - 220, 278);
  ctx.stroke();
  drawDiamond(ctx, W / 2, 278, 6, "#9C7A1C");

  // Indicted Offenses Box
  const boxX = 105;
  const boxY = 304;
  const boxW = W - 210;
  const boxH = 225;
  ctx.fillStyle = "#F5EFE0";
  ctx.beginPath();
  ctx.roundRect(boxX, boxY, boxW, boxH, 12);
  ctx.fill();
  ctx.strokeStyle = "#D4AF37";
  ctx.lineWidth = 2;
  ctx.stroke();

  ctx.fillStyle = "#7B1113";
  ctx.font = "bold 17px Arial, sans-serif";
  ctx.fillText("CONVICTION & CONFIRMED Q4 WORKPLACE OFFENSES:", W / 2, boxY + 34);

  let curY = boxY + 72;
  ctx.textAlign = "left";
  chosen.forEach((sin, idx) => {
    ctx.fillStyle = "#0F3D2E";
    ctx.font = "bold 15px Arial, sans-serif";
    ctx.fillText(`[CHARGE 0${idx + 1} • ${sin.category}]`, boxX + 34, curY);
    curY += 24;

    ctx.fillStyle = "#1E242B";
    ctx.font = "bold 20px Georgia, serif";
    const lines = wrapCanvasText(ctx, `“${sin.title}”`, boxW - 68);
    lines.slice(0, 2).forEach((ln) => {
      ctx.fillText(ln, boxX + 34, curY);
      curY += 26;
    });
    curY += 10;
  });

  // Holiday Sentence
  ctx.textAlign = "center";
  ctx.fillStyle = "#5C6470";
  ctx.font = "italic 19px Georgia, serif";
  const sentLines = wrapCanvasText(ctx, `Holiday Sentence: ${primary.sentence}`, W - 240);
  let sy = 568;
  sentLines.slice(0, 2).forEach((ln) => {
    ctx.fillText(ln, W / 2, sy);
    sy += 25;
  });

  // Official Gold & Crimson Wax Seal (Bottom Right-Center)
  const sealX = W - 185;
  const sealY = 648;
  ctx.fillStyle = "#D4AF37";
  ctx.beginPath();
  ctx.arc(sealX, sealY, 58, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = "#7B1113";
  ctx.beginPath();
  ctx.arc(sealX, sealY, 50, 0, Math.PI * 2);
  ctx.fill();

  ctx.strokeStyle = "#D4AF37";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.arc(sealX, sealY, 44, 0, Math.PI * 2);
  ctx.stroke();

  ctx.fillStyle = "#F3DF9B";
  ctx.font = "bold 11px Arial, sans-serif";
  ctx.fillText("NORTH POLE HR", sealX, sealY - 16);
  ctx.fillStyle = "#FFFFFF";
  ctx.font = "bold 17px Georgia, serif";
  ctx.fillText("CERTIFIED", sealX, sealY + 4);
  ctx.fillStyle = "#F3DF9B";
  ctx.font = "bold 12px Arial, sans-serif";
  ctx.fillText("NAUGHTY • 2026", sealX, sealY + 22);

  // Witness & Date (Bottom Left)
  ctx.textAlign = "left";
  ctx.fillStyle = "#0F3D2E";
  ctx.font = "bold 15px Arial, sans-serif";
  const todayStr = new Date().toISOString().slice(0, 10);
  ctx.fillText(`REPORTED BY:  ${witnessRaw.slice(0, 36)}`, 110, 642);
  ctx.fillText(`DATE FILED:   ${todayStr}   •   HR IMMUNITY EXPIRES JAN 2`, 110, 668);

  ctx.fillStyle = "#8C7A5B";
  ctx.font = "13px Arial, sans-serif";
  ctx.fillText("Roast a coworker free: shenli0714-ux.github.io/money/santa-roast", 110, 700);
}

function downloadPng() {
  const canvas = document.getElementById("verdict-canvas");
  const nameRaw = (document.getElementById("accused-name").value || "coworker")
    .trim()
    .replace(/[^a-zA-Z0-9]+/g, "_")
    .replace(/^_|_$/g, "") || "coworker";
  const link = document.createElement("a");
  link.download = `2026_Naughty_List_Verdict_${nameRaw}.png`;
  link.href = canvas.toDataURL("image/png");
  link.click();
}

async function copySlackText() {
  const nameRaw = (document.getElementById("accused-name").value || "Your Coworker").trim();
  const chosen = WORKPLACE_SINS.filter((s) => selectedIds.includes(s.id));
  const bullets = chosen.map((s) => `• [${s.category}] ${s.title}`).join("\n");
  const msg =
    `🎅 *OFFICIAL 2026 CORPORATE NAUGHTY LIST CITATION*\n` +
    `*Accused:* ${nameRaw}\n` +
    `*Confirmed Offenses:*\n${bullets}\n` +
    `*Sentence:* ${chosen[0].sentence}\n` +
    `Generate yours -> https://shenli0714-ux.github.io/money/santa-roast/`;

  const btn = document.getElementById("btn-copy");
  try {
    await navigator.clipboard.writeText(msg);
    const prev = btn.textContent;
    btn.textContent = "Copied for Slack / Teams!";
    setTimeout(() => {
      btn.textContent = prev;
    }, 2000);
  } catch (_) {
    alert(msg);
  }
}

function randomizeRoast() {
  const randName = SAMPLE_NAMES[Math.floor(Math.random() * SAMPLE_NAMES.length)];
  document.getElementById("accused-name").value = randName;

  const shuffled = [...WORKPLACE_SINS].sort(() => Math.random() - 0.5);
  selectedIds = [shuffled[0].id, shuffled[1].id];
  renderSinCheckboxes();
  drawVerdictCanvas();
}

async function loadConfig() {
  try {
    const resp = await fetch("./config.json", { cache: "no-store" });
    if (!resp.ok) return;
    const cfg = await resp.json();
    const ctaBtn = document.getElementById("cta-kit-btn");
    if (ctaBtn && cfg.kitUrl) {
      ctaBtn.href = cfg.kitUrl;
    }
    if (cfg.personalPriceUsd && ctaBtn) {
      ctaBtn.textContent = `Get the Complete 12-Page Printable Office Party Kit ($${cfg.personalPriceUsd}) →`;
    }
    const subNote = document.getElementById("cta-price-note");
    if (subNote && cfg.personalPriceUsd && cfg.officePriceUsd) {
      subNote.textContent = `Instant US Letter PDF Download • Personal Party Pack $${cfg.personalPriceUsd} • Whole Office Unlimited $${cfg.officePriceUsd}`;
    }
  } catch (err) {
    console.warn("Failed to load config.json:", err);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  renderSinCheckboxes();
  drawVerdictCanvas();
  loadConfig();

  document.getElementById("accused-name").addEventListener("input", drawVerdictCanvas);
  document.getElementById("witness-name").addEventListener("input", drawVerdictCanvas);
  document.getElementById("btn-download").addEventListener("click", downloadPng);
  document.getElementById("btn-copy").addEventListener("click", copySlackText);
  document.getElementById("btn-random").addEventListener("click", randomizeRoast);
});
