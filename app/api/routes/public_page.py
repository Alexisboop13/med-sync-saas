import json

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from app.core.config import settings

router = APIRouter(tags=["Public"])

# ── Self-booking page (/public/book/{clinic_slug}) ───────────────────────────

_BOOKING_PAGE = """<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Agendar Cita</title>
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    :root {
      --teal:       #0d9488;
      --teal-d:     #0f766e;
      --teal-l:     #e6f7f6;
      --teal-ll:    #f0fdfa;
      --amber:      #d97706;
      --amber-l:    #fef3c7;
      --gray-50:    #fafaf8;
      --gray-100:   #f4f4f0;
      --gray-200:   #e7e7e2;
      --gray-400:   #a8a89e;
      --gray-600:   #6b6b62;
      --gray-800:   #2d2d27;
      --red:        #dc2626;
      --red-l:      #fef2f2;
      --green:      #16a34a;
      --green-l:    #f0fdf4;
      --white:      #ffffff;
      --radius:     14px;
      --radius-sm:  8px;
      --shadow:     0 4px 24px rgba(13,148,136,.12), 0 1px 4px rgba(0,0,0,.06);
    }
    body {
      font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
      background: var(--gray-50);
      color: var(--gray-800);
      min-height: 100vh;
      display: flex;
      flex-direction: column;
    }

    /* ── Header ───────────────────────────────────────────────── */
    .page-header {
      background: var(--white);
      border-bottom: 1px solid var(--gray-200);
      padding: 1rem 1.5rem;
      display: flex;
      align-items: center;
      gap: .75rem;
      box-shadow: 0 2px 8px rgba(0,0,0,.05);
    }
    .logo-icon {
      width: 40px; height: 40px;
      background: var(--teal-l);
      border-radius: 10px;
      display: flex; align-items: center; justify-content: center;
      font-size: 1.3rem;
    }
    .logo-text { font-size: 1.1rem; font-weight: 700; color: var(--teal-d); }
    .logo-sub  { font-size: .76rem; color: var(--gray-600); margin-top: .1rem; }

    /* ── Steps progress ───────────────────────────────────────── */
    .steps-bar {
      background: var(--white);
      border-bottom: 1px solid var(--gray-200);
      padding: .9rem 1.5rem;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 0;
    }
    .step-item {
      display: flex;
      align-items: center;
      gap: .4rem;
      font-size: .78rem;
      color: var(--gray-400);
      font-weight: 500;
    }
    .step-item.active  { color: var(--teal-d); }
    .step-item.done    { color: var(--green); }
    .step-dot {
      width: 24px; height: 24px;
      border-radius: 50%;
      background: var(--gray-200);
      display: flex; align-items: center; justify-content: center;
      font-size: .72rem;
      font-weight: 700;
      flex-shrink: 0;
    }
    .step-item.active .step-dot { background: var(--teal); color: var(--white); }
    .step-item.done   .step-dot { background: var(--green); color: var(--white); font-size: .8rem; }
    .step-sep { width: 28px; height: 2px; background: var(--gray-200); margin: 0 .2rem; flex-shrink: 0; }
    .step-sep.done { background: var(--green); }

    /* ── Layout ───────────────────────────────────────────────── */
    main {
      flex: 1;
      display: flex;
      align-items: flex-start;
      justify-content: center;
      padding: 2rem 1rem 3rem;
    }
    .card {
      background: var(--white);
      border-radius: var(--radius);
      box-shadow: var(--shadow);
      padding: 2rem;
      width: 100%;
      max-width: 560px;
    }
    .card-title {
      font-size: 1.1rem;
      font-weight: 700;
      color: var(--gray-800);
      margin-bottom: 1.25rem;
    }

    /* ── Spinner / loading ────────────────────────────────────── */
    .spinner-wrap { text-align: center; padding: 3rem 0; }
    .spinner {
      width: 42px; height: 42px;
      border: 3px solid var(--gray-200);
      border-top-color: var(--teal);
      border-radius: 50%;
      animation: spin .8s linear infinite;
      margin: 0 auto 1.25rem;
    }
    @keyframes spin { to { transform: rotate(360deg); } }
    .spinner-wrap p { color: var(--gray-600); font-size: .94rem; }

    /* ── Error / success banners ──────────────────────────────── */
    .banner {
      padding: .85rem 1rem;
      border-radius: var(--radius-sm);
      font-size: .9rem;
      line-height: 1.5;
      text-align: center;
    }
    .banner-err     { background: var(--red-l);   color: var(--red);   font-weight: 600; }
    .banner-ok      { background: var(--green-l); color: var(--green); font-weight: 600; }
    .banner-info    { background: var(--teal-l);  color: var(--teal-d); }

    /* ── Doctor cards ─────────────────────────────────────────── */
    .doctor-list { display: flex; flex-direction: column; gap: .75rem; }
    .doctor-card {
      border: 2px solid var(--gray-200);
      border-radius: var(--radius-sm);
      padding: 1rem 1.1rem;
      cursor: pointer;
      transition: border-color .15s, background .15s;
      display: flex;
      align-items: flex-start;
      gap: .85rem;
    }
    .doctor-card:hover  { border-color: var(--teal); background: var(--teal-ll); }
    .doctor-card.active { border-color: var(--teal); background: var(--teal-l); }
    .doctor-avatar {
      width: 44px; height: 44px;
      border-radius: 50%;
      background: var(--teal-l);
      display: flex; align-items: center; justify-content: center;
      font-size: 1.4rem;
      flex-shrink: 0;
    }
    .doctor-info { flex: 1; }
    .doctor-name    { font-size: .97rem; font-weight: 700; }
    .doctor-spec    { font-size: .8rem;  color: var(--gray-600); margin-top: .15rem; }
    .doctor-dur     { font-size: .75rem; color: var(--teal-d); margin-top: .25rem; font-weight: 600; }
    .doctor-check {
      width: 22px; height: 22px;
      border-radius: 50%;
      border: 2px solid var(--gray-300);
      display: flex; align-items: center; justify-content: center;
      font-size: .7rem;
      flex-shrink: 0;
      margin-top: .1rem;
      color: transparent;
    }
    .doctor-card.active .doctor-check {
      background: var(--teal);
      border-color: var(--teal);
      color: var(--white);
    }

    /* ── Calendar ─────────────────────────────────────────────── */
    .cal-header {
      display: flex; align-items: center; justify-content: space-between;
      margin-bottom: 1rem;
    }
    .cal-nav-btn {
      background: var(--gray-100);
      border: none;
      border-radius: var(--radius-sm);
      width: 34px; height: 34px;
      cursor: pointer;
      font-size: 1rem;
      display: flex; align-items: center; justify-content: center;
      transition: background .12s;
    }
    .cal-nav-btn:hover { background: var(--teal-l); }
    .cal-month-lbl { font-size: .95rem; font-weight: 700; text-transform: capitalize; }

    .cal-grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 2px; }
    .cal-hdr  { text-align: center; font-size: .68rem; color: var(--gray-400); font-weight: 600; padding: .25rem 0; }
    .cal-day  {
      text-align: center; padding: .48rem .2rem;
      border-radius: 6px; font-size: .82rem; line-height: 1;
      color: var(--gray-200); cursor: default;
    }
    .cal-day.past    { color: var(--gray-200); }
    .cal-day.unavail { color: var(--gray-400); }
    .cal-day.avail   {
      background: var(--teal-l); color: var(--teal-d);
      font-weight: 600; cursor: pointer;
    }
    .cal-day.avail:hover  { background: var(--teal); color: var(--white); }
    .cal-day.today        { outline: 2px solid var(--amber); outline-offset: -2px; }
    .cal-day.selected     { background: var(--teal) !important; color: var(--white) !important; font-weight: 700; }

    /* ── Slots ────────────────────────────────────────────────── */
    .slots-section { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--gray-200); }
    .slots-lbl  { font-size: .82rem; font-weight: 600; color: var(--gray-600); margin-bottom: .6rem; }
    .slots-grid { display: flex; flex-wrap: wrap; gap: .45rem; }
    .slot-btn {
      padding: .45rem .9rem;
      border: 2px solid var(--teal-l);
      background: var(--white);
      color: var(--teal-d);
      border-radius: var(--radius-sm);
      font-size: .84rem; font-weight: 600;
      cursor: pointer;
      transition: all .12s;
    }
    .slot-btn:hover    { background: var(--teal-l); border-color: var(--teal); }
    .slot-btn.selected { background: var(--teal); color: var(--white); border-color: var(--teal); }

    /* ── Selected slot preview ────────────────────────────────── */
    .slot-preview {
      margin-top: .85rem;
      padding: .8rem 1rem;
      background: var(--teal-l);
      border: 1px solid var(--teal);
      border-radius: var(--radius-sm);
      font-size: .9rem;
      font-weight: 600;
      color: var(--teal-d);
    }

    /* ── Form ─────────────────────────────────────────────────── */
    .form-fields { display: flex; flex-direction: column; gap: 1rem; }
    .form-group label {
      display: block;
      font-size: .8rem;
      font-weight: 600;
      color: var(--gray-600);
      margin-bottom: .35rem;
      text-transform: uppercase;
      letter-spacing: .03em;
    }
    .form-group input,
    .form-group textarea {
      width: 100%;
      border: 2px solid var(--gray-200);
      border-radius: var(--radius-sm);
      padding: .65rem .85rem;
      font-size: .94rem;
      font-family: inherit;
      outline: none;
      transition: border-color .15s;
      background: var(--white);
    }
    .form-group input:focus,
    .form-group textarea:focus { border-color: var(--teal); }
    .form-group input.error,
    .form-group textarea.error { border-color: var(--red); }
    .field-err { font-size: .78rem; color: var(--red); margin-top: .25rem; }
    .form-group textarea { resize: vertical; min-height: 80px; }

    .booking-summary {
      background: var(--gray-100);
      border-radius: var(--radius-sm);
      padding: .85rem 1rem;
      margin-bottom: 1.25rem;
      font-size: .88rem;
      color: var(--gray-800);
      line-height: 1.7;
    }
    .booking-summary strong { color: var(--teal-d); }

    /* ── Buttons ──────────────────────────────────────────────── */
    .btn {
      display: flex; align-items: center; justify-content: center; gap: .4rem;
      padding: .85rem 1.25rem;
      border-radius: 10px;
      font-size: .95rem; font-weight: 600;
      cursor: pointer; border: none;
      transition: opacity .15s, transform .1s;
      line-height: 1.2;
      width: 100%;
    }
    .btn:hover:not(:disabled) { opacity: .88; }
    .btn:active:not(:disabled) { transform: scale(.97); }
    .btn:disabled { opacity: .5; cursor: not-allowed; }
    .btn-primary { background: var(--teal); color: var(--white); }
    .btn-secondary { background: var(--gray-100); color: var(--gray-600); margin-top: .6rem; }
    .btn-row { display: grid; gap: .6rem; margin-top: 1.5rem; }

    /* ── Success state ────────────────────────────────────────── */
    .success-wrap { text-align: center; padding: 1.5rem 0; }
    .success-icon { font-size: 3.5rem; margin-bottom: .75rem; }
    .success-title { font-size: 1.2rem; font-weight: 700; color: var(--green); margin-bottom: .5rem; }
    .success-text  { color: var(--gray-600); font-size: .92rem; line-height: 1.7; margin-bottom: 1.5rem; }
    .success-detail {
      background: var(--green-l);
      border-radius: var(--radius-sm);
      padding: .9rem 1rem;
      font-size: .88rem;
      color: var(--green);
      font-weight: 600;
      margin-bottom: 1rem;
    }

    .hidden { display: none !important; }
    footer  {
      text-align: center;
      padding: 1.5rem;
      font-size: .76rem;
      color: var(--gray-400);
    }

    @media (max-width: 480px) {
      .card { padding: 1.5rem; }
      .steps-bar { gap: .1rem; }
      .step-item span { display: none; }
      .step-sep { width: 16px; }
    }
  </style>
</head>
<body>

<header class="page-header">
  <div class="logo-icon">&#129487;</div>
  <div>
    <div class="logo-text" id="clinic-name">Cargando&hellip;</div>
    <div class="logo-sub">Agendar cita en l&iacute;nea</div>
  </div>
</header>

<!-- Step progress bar -->
<div class="steps-bar">
  <div class="step-item active" id="step-ind-1">
    <div class="step-dot" id="dot-1">1</div>
    <span>Doctor</span>
  </div>
  <div class="step-sep" id="sep-1"></div>
  <div class="step-item" id="step-ind-2">
    <div class="step-dot" id="dot-2">2</div>
    <span>Fecha y hora</span>
  </div>
  <div class="step-sep" id="sep-2"></div>
  <div class="step-item" id="step-ind-3">
    <div class="step-dot" id="dot-3">3</div>
    <span>Tus datos</span>
  </div>
  <div class="step-sep" id="sep-3"></div>
  <div class="step-item" id="step-ind-4">
    <div class="step-dot" id="dot-4">4</div>
    <span>Listo</span>
  </div>
</div>

<main>
  <div class="card">

    <!-- ── Global loading / error ─────────────────────────── -->
    <div id="global-loading" class="spinner-wrap">
      <div class="spinner"></div>
      <p>Cargando disponibilidad&hellip;</p>
    </div>
    <div id="global-error" class="hidden">
      <p class="banner banner-err" id="global-error-text">Error al cargar la información.</p>
    </div>

    <!-- ── Step 1: Doctor ─────────────────────────────────── -->
    <div id="step-1" class="hidden">
      <div class="card-title">&#129489;&#8205;&#9877;&#65039; Selecciona un doctor</div>
      <div id="doctor-list" class="doctor-list"></div>
      <div class="btn-row">
        <button class="btn btn-primary" id="btn-step1-next" onclick="goStep2()" disabled>
          Continuar &rarr;
        </button>
      </div>
    </div>

    <!-- ── Step 2: Date & time ────────────────────────────── -->
    <div id="step-2" class="hidden">
      <div class="card-title">&#128197; Elige fecha y hora</div>

      <div id="slots-loading" class="spinner-wrap" style="padding:2rem 0;">
        <div class="spinner" style="width:30px;height:30px;border-width:2px;"></div>
        <p style="font-size:.85rem;">Cargando horarios disponibles&hellip;</p>
      </div>

      <div id="cal-wrap" class="hidden">
        <div class="cal-header">
          <button class="cal-nav-btn" id="cal-prev" onclick="calNav(-7)" title="Semana anterior">&#8592;</button>
          <span class="cal-month-lbl" id="cal-week-label"></span>
          <button class="cal-nav-btn" id="cal-next" onclick="calNav(7)" title="Semana siguiente">&#8594;</button>
        </div>
        <div class="cal-grid" id="cal-grid"></div>

        <div id="slots-section" class="slots-section hidden">
          <div class="slots-lbl" id="slots-day-label"></div>
          <div id="slots-grid" class="slots-grid"></div>
          <div id="slot-preview" class="slot-preview hidden"></div>
        </div>

        <div id="no-slots-msg" class="banner banner-info hidden" style="margin-top:.75rem;">
          No hay horarios disponibles en los próximos 7 días.
        </div>
      </div>

      <div class="btn-row">
        <button class="btn btn-primary" id="btn-step2-next" onclick="goStep3()" disabled>
          Continuar &rarr;
        </button>
        <button class="btn btn-secondary" onclick="goStep1()">&#8592; Cambiar doctor</button>
      </div>
    </div>

    <!-- ── Step 3: Patient form ───────────────────────────── -->
    <div id="step-3" class="hidden">
      <div class="card-title">&#128101; Tus datos</div>

      <div class="booking-summary" id="booking-summary"></div>

      <form class="form-fields" id="booking-form" onsubmit="submitBooking(event)">
        <div class="form-group">
          <label for="f-name">Nombre completo *</label>
          <input id="f-name" type="text" placeholder="Ej: María García López" maxlength="200" autocomplete="name" />
          <div class="field-err hidden" id="err-name"></div>
        </div>
        <div class="form-group">
          <label for="f-email">Correo electrónico *</label>
          <div style="display:flex;gap:8px;align-items:flex-start;">
            <input id="f-email" type="email" placeholder="tu@correo.com" maxlength="200" autocomplete="email" style="flex:1;min-width:0;" />
            <button type="button" id="btn-send-code" onclick="sendVerificationCode()" class="btn btn-secondary" style="flex-shrink:0;padding:9px 14px;font-size:.82rem;white-space:nowrap;">Enviar código</button>
          </div>
          <div id="email-verified-badge" class="hidden" style="margin-top:6px;color:#16a34a;font-weight:600;font-size:.85rem;">&#10003; Correo verificado</div>
          <div id="code-section" class="hidden" style="margin-top:10px;">
            <div style="font-size:.82rem;color:var(--gray-600);margin-bottom:6px;">Ingresa el código de 6 dígitos enviado a tu correo (válido 15 min):</div>
            <div style="display:flex;gap:8px;align-items:flex-start;">
              <input id="f-code" type="text" inputmode="numeric" placeholder="000000" maxlength="6" style="width:130px;letter-spacing:4px;font-size:1.1rem;text-align:center;" />
              <button type="button" id="btn-check-code" onclick="checkVerificationCode()" class="btn btn-secondary" style="padding:9px 14px;font-size:.82rem;">Verificar</button>
            </div>
            <div class="field-err hidden" id="err-code"></div>
          </div>
          <div class="field-err hidden" id="err-email"></div>
        </div>
        <div class="form-group">
          <label for="f-phone">Teléfono *</label>
          <input id="f-phone" type="tel" placeholder="Ej: 5512345678" maxlength="30" autocomplete="tel" />
          <div class="field-err hidden" id="err-phone"></div>
        </div>
        <div class="form-group">
          <label for="f-reason">Motivo de la consulta (opcional)</label>
          <textarea id="f-reason" placeholder="Ej: Revisión de rutina, dolor de muela..." maxlength="300"></textarea>
        </div>

        <div id="submit-error" class="banner banner-err hidden"></div>

        <div class="btn-row">
          <button class="btn btn-primary" type="submit" id="btn-submit" disabled>
            &#128197; Confirmar cita
          </button>
          <button class="btn btn-secondary" type="button" onclick="goStep2()">&#8592; Cambiar horario</button>
        </div>
      </form>
    </div>

    <!-- ── Step 4: Success ────────────────────────────────── -->
    <div id="step-4" class="hidden">
      <div class="success-wrap">
        <div class="success-icon">&#9989;</div>
        <div class="success-title">¡Cita agendada!</div>
        <p class="success-text">
          Tu cita ha sido confirmada. Te hemos enviado un correo
          con los detalles y un enlace para gestionar tu cita.
        </p>
        <div class="success-detail" id="success-detail"></div>
        <p style="font-size:.82rem;color:var(--gray-600);">
          Revisa tu correo y guarda el enlace para confirmar, cancelar
          o reagendar si lo necesitas.
        </p>
      </div>
    </div>

  </div>
</main>

<footer id="page-footer">MedSync &mdash; Sistema de Citas</footer>

<script>
const SLUG        = "__CLINIC_SLUG__";
const API_BASE    = window.location.origin + "/api/v1/public/book/" + SLUG;
const VERIFY_BASE = window.location.origin + "/api/v1/public/verify";

// ── State ──────────────────────────────────────────────────────────────────
let clinicInfo   = null;   // ClinicPublicInfo
let selectedDoc  = null;   // DoctorPublicInfo
let allSlots     = [];     // [{starts_at: Date, ends_at: Date}]
let selectedDate = null;   // "YYYY-MM-DD"
let selectedSlot = null;   // {starts_at: Date, ends_at: Date}
let calOffset         = 0;      // days offset from today for calendar week start
let verificationToken = null;  // set by checkVerificationCode(); required for booking

// ── Utilities ──────────────────────────────────────────────────────────────
function $(id) { return document.getElementById(id); }
function show(id) { $(id).classList.remove("hidden"); }
function hide(id) { $(id).classList.add("hidden"); }
function pad2(n) { return String(n).padStart(2, "0"); }

function toLocalDateStr(d) {
  return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate());
}

function cap(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s; }

function fmtDate(iso) {
  return cap(new Date(iso).toLocaleDateString("es-MX", {
    weekday: "long", day: "numeric", month: "long"
  }));
}

function fmtTime12(dt) {
  return dt.toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit", hour12: true });
}

function fmtSlot(slot) {
  return fmtDate(slot.starts_at) + " • " + fmtTime12(slot.starts_at) + "–" + fmtTime12(slot.ends_at);
}

// ── Step indicators ────────────────────────────────────────────────────────
function setStepActive(n) {
  for (let i = 1; i <= 4; i++) {
    const ind = $("step-ind-" + i);
    const dot = $("dot-" + i);
    ind.classList.remove("active", "done");
    if (i < n) {
      ind.classList.add("done");
      dot.textContent = "✓";
    } else if (i === n) {
      ind.classList.add("active");
      dot.textContent = i;
    } else {
      dot.textContent = i;
    }
  }
  for (let i = 1; i <= 3; i++) {
    const sep = $("sep-" + i);
    sep.classList.toggle("done", i < n);
  }
}

// ── Navigation ─────────────────────────────────────────────────────────────
function showStep(n) {
  [1,2,3,4].forEach(i => hide("step-" + i));
  show("step-" + n);
  setStepActive(n);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function goStep1() {
  selectedDoc  = null;
  selectedSlot = null;
  allSlots     = [];
  calOffset    = 0;
  document.querySelectorAll(".doctor-card").forEach(c => c.classList.remove("active"));
  $("btn-step1-next").disabled = true;
  showStep(1);
}

async function goStep2() {
  if (!selectedDoc) return;
  showStep(2);
  hide("cal-wrap");
  hide("no-slots-msg");
  show("slots-loading");

  selectedSlot = null;
  selectedDate = null;
  calOffset    = 0;
  $("btn-step2-next").disabled = true;

  await loadSlots();
}

function goStep3() {
  if (!selectedSlot) return;
  resetEmailVerification();
  showStep(3);
  renderBookingSummary();
}

function goStep4() { showStep(4); }

// ── Slots loading ──────────────────────────────────────────────────────────
async function loadSlots() {
  const today = new Date();
  const start = new Date(today);
  start.setDate(today.getDate() + calOffset);
  const end = new Date(start);
  end.setDate(start.getDate() + 6);

  const params = new URLSearchParams({
    doctor_id:  selectedDoc.id,
    start_date: toLocalDateStr(start),
    end_date:   toLocalDateStr(end),
  });

  try {
    const res = await fetch(API_BASE + "/slots?" + params);
    if (!res.ok) throw new Error();
    const data = await res.json();
    allSlots = data.slots.map(s => ({
      starts_at: new Date(s.starts_at),
      ends_at:   new Date(s.ends_at),
    }));
  } catch {
    allSlots = [];
  }

  hide("slots-loading");
  hide("slots-section");
  hide("slot-preview");
  $("btn-step2-next").disabled = true;
  selectedDate = null;
  selectedSlot = null;

  if (allSlots.length === 0) {
    show("no-slots-msg");
    show("cal-wrap");
  } else {
    hide("no-slots-msg");
    renderCal();
    show("cal-wrap");
  }
}

// ── Calendar navigation ────────────────────────────────────────────────────
async function calNav(delta) {
  calOffset += delta;
  if (calOffset < 0) calOffset = 0;
  hide("cal-wrap");
  show("slots-loading");
  await loadSlots();
}

// ── Calendar render ────────────────────────────────────────────────────────
function renderCal() {
  const today   = new Date();
  const weekStart = new Date(today);
  weekStart.setDate(today.getDate() + calOffset);
  weekStart.setHours(0, 0, 0, 0);

  const weekEnd = new Date(weekStart);
  weekEnd.setDate(weekStart.getDate() + 6);

  const availSet = new Set(allSlots.map(s => toLocalDateStr(s.starts_at)));
  const todayStr = toLocalDateStr(today);

  // Week label
  const opts = { day: "numeric", month: "short" };
  $("cal-week-label").textContent =
    cap(weekStart.toLocaleDateString("es-MX", opts)) + " – " +
    cap(weekEnd.toLocaleDateString("es-MX", opts));

  // Disable prev if at today
  $("cal-prev").disabled = calOffset <= 0;

  const DAY_HDRS = ["Do","Lu","Ma","Mi","Ju","Vi","Sá"];
  const grid = $("cal-grid");
  grid.innerHTML = "";

  DAY_HDRS.forEach(h => {
    const el = document.createElement("div");
    el.className = "cal-hdr";
    el.textContent = h;
    grid.appendChild(el);
  });

  // Fill blanks before weekStart.getDay()
  const startDow = weekStart.getDay();
  for (let i = 0; i < startDow; i++) {
    const blank = document.createElement("div");
    blank.className = "cal-day";
    grid.appendChild(blank);
  }

  // Fill 7 days
  for (let d = 0; d < 7; d++) {
    const dt = new Date(weekStart);
    dt.setDate(weekStart.getDate() + d);
    const ds  = toLocalDateStr(dt);
    const isPast  = dt < new Date(today.getFullYear(), today.getMonth(), today.getDate());
    const isAvail = availSet.has(ds);
    const isToday = ds === todayStr;
    const isSel   = ds === selectedDate;

    const el = document.createElement("div");
    let cls = "cal-day";
    if (isPast)        cls += " past";
    else if (isAvail)  cls += " avail";
    else               cls += " unavail";
    if (isToday) cls += " today";
    if (isSel)   cls += " selected";
    el.className = cls;
    el.textContent = dt.getDate();

    if (isAvail && !isPast) {
      el.addEventListener("click", () => selectCalDay(ds));
    }
    grid.appendChild(el);
  }
}

function selectCalDay(ds) {
  selectedDate = ds;
  selectedSlot = null;
  $("btn-step2-next").disabled = true;
  hide("slot-preview");
  renderCal();

  const daySlots = allSlots.filter(s => toLocalDateStr(s.starts_at) === ds);
  $("slots-day-label").textContent =
    "Horarios para " + fmtDate(daySlots[0].starts_at + "");

  const grid = $("slots-grid");
  grid.innerHTML = "";
  daySlots.forEach(slot => {
    const btn = document.createElement("button");
    btn.className = "slot-btn";
    btn.textContent = fmtTime12(slot.starts_at);
    btn.type = "button";
    btn.addEventListener("click", () => selectSlot(slot, btn));
    grid.appendChild(btn);
  });

  show("slots-section");
  $("slots-section").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function selectSlot(slot, clickedBtn) {
  selectedSlot = slot;
  document.querySelectorAll(".slot-btn").forEach(b => b.classList.remove("selected"));
  clickedBtn.classList.add("selected");
  $("slot-preview").textContent = "Seleccionado: " + fmtSlot(slot);
  show("slot-preview");
  $("btn-step2-next").disabled = false;
}

// ── Booking summary ────────────────────────────────────────────────────────
function renderBookingSummary() {
  if (!selectedDoc || !selectedSlot) return;
  $("booking-summary").innerHTML =
    "<strong>Doctor:</strong> " + selectedDoc.title + " " + selectedDoc.name + "<br>" +
    "<strong>Fecha:</strong> " + fmtDate(selectedSlot.starts_at) + "<br>" +
    "<strong>Hora:</strong> " + fmtTime12(selectedSlot.starts_at) + "–" + fmtTime12(selectedSlot.ends_at);
}

// ── Form validation & submit ───────────────────────────────────────────────
function clearErrors() {
  ["name","email","phone"].forEach(f => {
    $("f-" + f).classList.remove("error");
    const err = $("err-" + f);
    err.textContent = "";
    err.classList.add("hidden");
  });
  const errCode = $("err-code");
  if (errCode) { errCode.textContent = ""; errCode.classList.add("hidden"); }
  hide("submit-error");
}

function setFieldErr(field, msg) {
  $("f-" + field).classList.add("error");
  const el = $("err-" + field);
  el.textContent = msg;
  el.classList.remove("hidden");
}

async function sendVerificationCode() {
  const emailEl = $("f-email");
  const email   = emailEl.value.trim().toLowerCase();
  if (!email.includes("@") || !email.split("@")[1]?.includes(".")) {
    setFieldErr("email", "Ingresa un correo válido antes de enviar el código.");
    return;
  }
  emailEl.classList.remove("error");
  $("err-email").classList.add("hidden");

  const btn = $("btn-send-code");
  btn.disabled = true;
  btn.textContent = "Enviando…";

  try {
    const res = await fetch(`${VERIFY_BASE}/send-code`, {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ email }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      setFieldErr("email", data.detail || "No se pudo enviar el código. Intenta de nuevo.");
      btn.disabled = false;
      btn.textContent = "Reenviar código";
      return;
    }
    emailEl.disabled = true;
    show("code-section");
    btn.textContent = "Reenviar código";
    btn.disabled = false;
  } catch {
    setFieldErr("email", "Error de conexión. Intenta de nuevo.");
    btn.disabled = false;
    btn.textContent = "Enviar código";
  }
}

async function checkVerificationCode() {
  const email = $("f-email").value.trim().toLowerCase();
  const code  = $("f-code").value.trim();
  const errEl = $("err-code");

  if (!/^\d{6}$/.test(code)) {
    errEl.textContent = "Ingresa el código de 6 dígitos recibido en tu correo.";
    errEl.classList.remove("hidden");
    return;
  }
  errEl.classList.add("hidden");

  const btn = $("btn-check-code");
  btn.disabled = true;
  btn.textContent = "Verificando…";

  try {
    const res = await fetch(`${VERIFY_BASE}/check-code`, {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ email, code }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.verified) {
      errEl.textContent = data.detail || "Código incorrecto o expirado.";
      errEl.classList.remove("hidden");
      btn.disabled = false;
      btn.textContent = "Verificar";
      return;
    }
    verificationToken = data.token;
    hide("code-section");
    show("email-verified-badge");
    $("btn-send-code").style.display = "none";
    $("btn-submit").disabled = false;
  } catch {
    errEl.textContent = "Error de conexión. Intenta de nuevo.";
    errEl.classList.remove("hidden");
    btn.disabled = false;
    btn.textContent = "Verificar";
  }
}

function resetEmailVerification() {
  verificationToken = null;
  const emailEl = $("f-email");
  if (emailEl) { emailEl.disabled = false; emailEl.value = ""; }
  const codeEl = $("f-code");
  if (codeEl) codeEl.value = "";
  hide("code-section");
  hide("email-verified-badge");
  const sendBtn = $("btn-send-code");
  if (sendBtn) {
    sendBtn.textContent = "Enviar código";
    sendBtn.disabled = false;
    sendBtn.style.display = "";
  }
  const submitBtn = $("btn-submit");
  if (submitBtn) submitBtn.disabled = true;
  const errCode = $("err-code");
  if (errCode) { errCode.textContent = ""; errCode.classList.add("hidden"); }
}

async function submitBooking(evt) {
  evt.preventDefault();
  clearErrors();

  const name   = $("f-name").value.trim();
  const email  = $("f-email").value.trim();
  const phone  = $("f-phone").value.trim();
  const reason = $("f-reason").value.trim() || null;

  let valid = true;
  if (name.length < 2)  { setFieldErr("name",  "Ingresa tu nombre completo."); valid = false; }
  if (!email.includes("@") || !email.split("@")[1]?.includes(".")) {
    setFieldErr("email", "Ingresa un correo válido."); valid = false;
  }
  if (phone.replace(/\\D/g, "").length < 7) {
    setFieldErr("phone", "Ingresa un teléfono válido."); valid = false;
  }
  if (!valid) return;

  if (!verificationToken) {
    setFieldErr("email", "Debes verificar tu correo electrónico antes de confirmar la cita.");
    return;
  }

  const btn = $("btn-submit");
  btn.disabled = true;
  btn.textContent = "Agendando…";

  try {
    const res = await fetch(API_BASE, {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        doctor_id:          selectedDoc.id,
        starts_at:          selectedSlot.starts_at.toISOString(),
        ends_at:            selectedSlot.ends_at.toISOString(),
        patient_name:       name,
        patient_email:      email,
        patient_phone:      phone,
        reason,
        verification_token: verificationToken,
      }),
    });
    const data = await res.json();

    if (!res.ok) {
      const errEl = $("submit-error");
      errEl.textContent = data.detail || "No se pudo agendar la cita. Intenta de nuevo.";
      errEl.classList.remove("hidden");
      btn.disabled = false;
      btn.textContent = "Confirmar cita";
      return;
    }

    $("success-detail").innerHTML =
      "&#128197; " + fmtSlot(selectedSlot) + "<br>" +
      "&#128231; Confirmación enviada a <strong>" + email + "</strong>";
    goStep4();
  } catch {
    const errEl = $("submit-error");
    errEl.textContent = "Error de conexión. Por favor, intenta de nuevo.";
    errEl.classList.remove("hidden");
    btn.disabled = false;
    btn.textContent = "Confirmar cita";
  }
}

// ── Doctor card selection ──────────────────────────────────────────────────
function buildDoctorCards(doctors) {
  const list = $("doctor-list");
  list.innerHTML = "";
  if (doctors.length === 0) {
    list.innerHTML = "<p class=\\"banner banner-info\\">No hay doctores disponibles en este momento.</p>";
    return;
  }
  doctors.forEach(doc => {
    const card = document.createElement("div");
    card.className = "doctor-card";
    card.dataset.id = doc.id;
    card.innerHTML =
      "<div class=\\"doctor-avatar\\">&#129489;&#8205;&#9877;&#65039;</div>" +
      "<div class=\\"doctor-info\\">" +
        "<div class=\\"doctor-name\\">" + doc.title + " " + doc.name + "</div>" +
        "<div class=\\"doctor-spec\\">" + doc.specialty + "</div>" +
        "<div class=\\"doctor-dur\\">" + doc.duration_minutes + " min por consulta</div>" +
        (doc.bio ? "<div style=\\"font-size:.78rem;color:var(--gray-600);margin-top:.3rem;\\">" + doc.bio + "</div>" : "") +
      "</div>" +
      "<div class=\\"doctor-check\\">&#10003;</div>";
    card.addEventListener("click", () => {
      document.querySelectorAll(".doctor-card").forEach(c => c.classList.remove("active"));
      card.classList.add("active");
      selectedDoc = doc;
      $("btn-step1-next").disabled = false;
    });
    list.appendChild(card);
  });
}

// ── Init ───────────────────────────────────────────────────────────────────
(async function init() {
  try {
    const res = await fetch(API_BASE + "/info");
    if (!res.ok) throw new Error();
    clinicInfo = await res.json();

    $("clinic-name").textContent = clinicInfo.clinic_name;
    $("page-footer").textContent = clinicInfo.clinic_name + " — Sistema de citas en línea";

    hide("global-loading");
    buildDoctorCards(clinicInfo.doctors);
    show("step-1");
    setStepActive(1);
  } catch {
    hide("global-loading");
    $("global-error-text").textContent =
      "No se pudo cargar la información de la clínica. Verifica el enlace e intenta de nuevo.";
    show("global-error");
  }
})();
</script>
</body>
</html>"""


@router.get("/public/book/{clinic_slug}", response_class=HTMLResponse, include_in_schema=False)
async def booking_page(clinic_slug: str):
    """Self-booking HTML page — no authentication required."""
    html = _BOOKING_PAGE.replace("__CLINIC_SLUG__", clinic_slug)
    return HTMLResponse(content=html)

_HTML = """<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="robots" content="noindex" />
  <title>Tu cita</title>
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    :root {
      --blue: #1a7db0; --blue-dark: #0f5a80; --blue-light: #e8f3f9;
      --gray-50: #f7f8fa; --gray-100: #f1f3f6; --gray-200: #e2e6eb;
      --gray-400: #8a929d; --gray-600: #5b6470; --gray-800: #111418;
      --red: #c9372c; --red-light: #fdf0ef; --green: #1f8f4e; --green-light: #ecf7f0;
      --amber: #a86b00; --amber-light: #fdf6e7; --white: #fff;
      --radius: 14px;
      --shadow: 0 1px 2px rgba(17,20,24,.04), 0 8px 24px rgba(17,20,24,.06);
      color-scheme: light;
    }
    html { -webkit-text-size-adjust: 100%; }
    body {
      font-family: system-ui, -apple-system, 'Segoe UI', sans-serif;
      background: var(--gray-50); color: var(--gray-800);
      min-height: 100vh; display: flex; flex-direction: column;
      font-size: 1rem; line-height: 1.45;
    }
    .hidden { display: none !important; }

    header.top {
      background: var(--white); border-bottom: 1px solid var(--gray-200);
      padding: 1rem 1.25rem; padding-top: max(1rem, env(safe-area-inset-top));
    }
    .top-inner { max-width: 480px; margin: 0 auto; display: flex; align-items: center; gap: .75rem; }
    .clinic-mark {
      width: 40px; height: 40px; border-radius: 12px; flex-shrink: 0;
      background: var(--blue-light); color: var(--blue-dark);
      display: flex; align-items: center; justify-content: center; font-weight: 700;
    }
    .clinic-name { font-size: 1.05rem; font-weight: 700; line-height: 1.25; }
    .clinic-sub  { font-size: .8125rem; color: var(--gray-600); }

    main { flex: 1; width: 100%; max-width: 480px; margin: 0 auto; padding: 1.25rem 1rem 2.5rem; }
    .hello { font-size: 1.375rem; font-weight: 700; margin-bottom: .25rem; }
    .hello-sub { color: var(--gray-600); font-size: .9375rem; margin-bottom: 1rem; }

    .card {
      background: var(--white); border: 1px solid var(--gray-200);
      border-radius: var(--radius); box-shadow: var(--shadow); padding: 1.125rem 1.125rem .5rem;
    }
    .card-top { display: flex; align-items: center; justify-content: space-between; gap: .75rem; margin-bottom: .5rem; }
    .card-title { font-size: .8125rem; font-weight: 600; color: var(--gray-600); text-transform: uppercase; letter-spacing: .04em; }
    .badge { font-size: .75rem; font-weight: 700; padding: .25rem .65rem; border-radius: 999px; white-space: nowrap; }
    .badge-blue  { background: var(--blue-light); color: var(--blue-dark); }
    .badge-green { background: var(--green-light); color: var(--green); }
    .badge-red   { background: var(--red-light); color: var(--red); }
    .badge-gray  { background: var(--gray-100); color: var(--gray-600); }

    .rows { list-style: none; }
    .row { display: flex; gap: .85rem; padding: .7rem 0; border-top: 1px solid var(--gray-100); }
    .row:first-child { border-top: 0; }
    .row-ico {
      width: 36px; height: 36px; border-radius: 10px; flex-shrink: 0;
      background: var(--blue-light); color: var(--blue-dark);
      display: flex; align-items: center; justify-content: center;
    }
    .row-ico svg { width: 18px; height: 18px; }
    .row-label { font-size: .75rem; color: var(--gray-600); }
    .row-value { font-size: 1rem; font-weight: 600; }

    .actions { display: flex; flex-direction: column; gap: .625rem; margin-top: 1.25rem; }
    .btn {
      display: flex; align-items: center; justify-content: center; gap: .5rem;
      width: 100%; min-height: 50px; padding: .8rem 1rem; border-radius: 12px;
      font: inherit; font-size: 1rem; font-weight: 600; cursor: pointer;
      border: 1.5px solid transparent; text-decoration: none;
      -webkit-tap-highlight-color: transparent; transition: background .15s, opacity .15s;
    }
    .btn:disabled { opacity: .6; cursor: default; }
    .btn svg { width: 20px; height: 20px; flex-shrink: 0; }
    .btn-primary   { background: var(--blue); color: var(--white); }
    .btn-primary:active:not(:disabled) { background: var(--blue-dark); }
    .btn-secondary { background: var(--white); color: var(--blue-dark); border-color: var(--gray-200); }
    .btn-danger    { background: var(--white); color: var(--red); border-color: var(--gray-200); }
    .btn-danger-solid { background: var(--red); color: var(--white); }
    .btn-whatsapp  { background: #1f8f4e; color: var(--white); }
    .btn-link {
      background: none; border: 0; color: var(--blue-dark); font: inherit; font-size: .9375rem;
      font-weight: 600; text-decoration: underline; cursor: pointer; padding: .6rem; min-height: 44px;
    }

    .note {
      border-radius: 12px; padding: .85rem 1rem; font-size: .9375rem; margin-top: 1rem;
    }
    .note-ok    { background: var(--green-light); color: #17673a; }
    .note-warn  { background: var(--amber-light); color: #6f4700; }
    .note-err   { background: var(--red-light); color: var(--red); }
    .note-info  { background: var(--blue-light); color: var(--blue-dark); }
    .note strong { display: block; margin-bottom: .15rem; }
    .contact { display: flex; flex-direction: column; gap: .5rem; margin-top: .75rem; }

    .done { text-align: center; padding: 1.75rem 1rem 1rem; }
    .done-ico {
      width: 64px; height: 64px; border-radius: 50%; margin: 0 auto .9rem;
      display: flex; align-items: center; justify-content: center;
    }
    .done-ico svg { width: 34px; height: 34px; }
    .done-ok .done-ico  { background: var(--green-light); color: var(--green); }
    .done-cancel .done-ico { background: var(--gray-100); color: var(--gray-600); }
    .done h2 { font-size: 1.25rem; margin-bottom: .35rem; }
    .done p  { color: var(--gray-600); }

    .state { text-align: center; padding: 3rem 1rem; color: var(--gray-600); }
    .spinner {
      width: 36px; height: 36px; margin: 0 auto 1rem; border-radius: 50%;
      border: 3px solid var(--gray-200); border-top-color: var(--blue); animation: spin .8s linear infinite;
    }
    @keyframes spin { to { transform: rotate(360deg); } }
    .state h2 { color: var(--gray-800); font-size: 1.15rem; margin-bottom: .35rem; }

    /* Pedir otro horario */
    .panel { margin-top: 1.25rem; }
    .panel-head { display: flex; align-items: center; justify-content: space-between; gap: .5rem; margin-bottom: .75rem; }
    .panel-title { font-size: 1.0625rem; font-weight: 700; }
    .days { display: flex; gap: .5rem; overflow-x: auto; padding-bottom: .5rem; scroll-snap-type: x proximity; -webkit-overflow-scrolling: touch; }
    .day {
      flex: 0 0 auto; min-width: 64px; padding: .55rem .5rem; border-radius: 12px; text-align: center;
      background: var(--white); border: 1.5px solid var(--gray-200); cursor: pointer; font: inherit; color: inherit;
      scroll-snap-align: start;
    }
    .day small { display: block; font-size: .75rem; color: var(--gray-600); text-transform: capitalize; }
    .day b { font-size: 1.125rem; }
    .day[aria-pressed="true"] { background: var(--blue); border-color: var(--blue); color: var(--white); }
    .day[aria-pressed="true"] small { color: #d6ebf5; }
    .times-label { font-size: .875rem; color: var(--gray-600); margin: .75rem 0 .5rem; }
    .times { display: grid; grid-template-columns: repeat(3, 1fr); gap: .5rem; }
    .time {
      min-height: 46px; border-radius: 10px; border: 1.5px solid var(--gray-200); background: var(--white);
      font: inherit; font-size: .9375rem; font-weight: 600; color: var(--blue-dark); cursor: pointer;
    }
    .time[aria-pressed="true"] { background: var(--blue); border-color: var(--blue); color: var(--white); }

    /* Ventanas */
    .overlay {
      position: fixed; inset: 0; background: rgba(17,20,24,.45); z-index: 50;
      display: flex; align-items: flex-end; justify-content: center; padding: 0;
    }
    .sheet {
      background: var(--white); width: 100%; max-width: 480px; border-radius: 18px 18px 0 0;
      padding: 1.25rem 1.25rem max(1.25rem, env(safe-area-inset-bottom));
      box-shadow: 0 -8px 32px rgba(17,20,24,.18);
    }
    .sheet-head { display: flex; align-items: flex-start; justify-content: space-between; gap: .75rem; margin-bottom: .5rem; }
    .sheet h2 { font-size: 1.125rem; }
    .sheet p { color: var(--gray-600); margin-bottom: 1rem; }
    .x {
      width: 40px; height: 40px; border-radius: 50%; border: 0; background: var(--gray-100);
      font-size: 1.25rem; line-height: 1; cursor: pointer; color: var(--gray-600); flex-shrink: 0;
    }
    .sheet .actions { margin-top: .5rem; }
    textarea {
      width: 100%; min-height: 96px; border: 1.5px solid var(--gray-200); border-radius: 12px;
      padding: .75rem; font: inherit; font-size: 1rem; resize: vertical; margin-bottom: .25rem;
    }
    textarea:focus { outline: 2px solid var(--blue); outline-offset: 1px; }
    @media (min-width: 560px) {
      .overlay { align-items: center; padding: 1rem; }
      .sheet { border-radius: 18px; }
    }

    footer { text-align: center; padding: 1.25rem; font-size: .75rem; color: var(--gray-400); }
  </style>
</head>
<body>

<header class="top">
  <div class="top-inner">
    <div class="clinic-mark" id="clinic-mark" aria-hidden="true">+</div>
    <div>
      <div class="clinic-name" id="clinic-name">Tu consultorio</div>
      <div class="clinic-sub">Tu cita</div>
    </div>
  </div>
</header>

<main id="main-content">

  <section id="state-loading" class="state" aria-live="polite">
    <div class="spinner"></div>
    <p>Cargando tu cita…</p>
  </section>

  <section id="state-error" class="state hidden" role="alert">
    <h2>No encontramos tu cita</h2>
    <p id="error-text">El enlace no es válido o ya expiró.</p>
  </section>

  <section id="state-appt" class="hidden">
    <h1 class="hello" id="hello">Hola</h1>
    <p class="hello-sub" id="hello-sub">Estos son los datos de tu cita.</p>

    <article class="card" aria-labelledby="card-title">
      <div class="card-top">
        <span class="card-title" id="card-title">Tu cita</span>
        <span class="badge" id="appt-status"></span>
      </div>
      <ul class="rows">
        <li class="row">
          <span class="row-ico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg></span>
          <div><div class="row-label">Fecha</div><div class="row-value" id="appt-date"></div></div>
        </li>
        <li class="row">
          <span class="row-ico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg></span>
          <div><div class="row-label">Hora</div><div class="row-value" id="appt-time"></div></div>
        </li>
        <li class="row">
          <span class="row-ico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/></svg></span>
          <div><div class="row-label">Doctor</div><div class="row-value" id="appt-doctor"></div></div>
        </li>
        <li class="row hidden" id="row-reason">
          <span class="row-ico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M8 13h8M8 17h5"/></svg></span>
          <div><div class="row-label">Motivo</div><div class="row-value" id="appt-reason"></div></div>
        </li>
      </ul>
    </article>

    <!-- Las tres acciones -->
    <div id="actions" class="actions">
      <button type="button" class="btn btn-primary" id="btn-confirm">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>
        Confirmar asistencia
      </button>
      <button type="button" class="btn btn-secondary" id="btn-other">Pedir otro horario</button>
      <button type="button" class="btn btn-danger" id="btn-cancel">Cancelar cita</button>
    </div>

    <div id="confirmed-note" class="note note-ok hidden" role="status">
      <strong>Ya confirmaste tu asistencia.</strong>Te esperamos.
    </div>

    <!-- Ya no se puede cancelar -->
    <div id="late-box" class="note note-warn hidden">
      <strong>Ya no puedes cancelar en línea.</strong>
      <span id="late-text"></span>
      <div class="contact" data-contact></div>
    </div>

    <!-- Estado final (completada, cancelada, etc.) -->
    <div id="final-box" class="note note-info hidden">
      <span id="final-text"></span>
      <div class="contact" data-contact></div>
    </div>

    <div id="action-error" class="note note-err hidden" role="alert"></div>

    <!-- Pedir otro horario -->
    <section id="panel" class="panel hidden" aria-labelledby="panel-title">
      <div class="panel-head">
        <h2 class="panel-title" id="panel-title">Elige otro horario</h2>
        <button type="button" class="btn-link" id="btn-panel-back">Volver</button>
      </div>
      <p id="panel-loading" class="times-label">Buscando horarios libres…</p>
      <div id="panel-days" class="days" role="group" aria-label="Días con horarios libres"></div>
      <p id="panel-times-label" class="times-label hidden"></p>
      <div id="panel-times" class="times" role="group" aria-label="Horarios libres"></div>
      <div id="panel-confirm" class="actions hidden">
        <button type="button" class="btn btn-primary" id="btn-move"></button>
      </div>
      <p id="panel-empty" class="note note-info hidden">No hay horarios libres en las próximas semanas.</p>
      <button type="button" class="btn-link" id="btn-open-note">¿Ninguno te queda? Escríbenos una nota</button>
    </section>

    <!-- Hecho -->
    <section id="done" class="done hidden" role="status" aria-live="polite">
      <div class="done-ico" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>
      </div>
      <h2 id="done-title"></h2>
      <p id="done-text"></p>
      <div class="contact" data-contact></div>
    </section>
  </section>
</main>

<!-- Confirmar cancelación -->
<div id="ov-cancel" class="overlay hidden" role="dialog" aria-modal="true" aria-labelledby="ov-cancel-title">
  <div class="sheet">
    <div class="sheet-head">
      <h2 id="ov-cancel-title">¿Cancelar tu cita?</h2>
      <button type="button" class="x" data-close aria-label="Cerrar">&times;</button>
    </div>
    <p id="ov-cancel-text"></p>
    <div class="actions">
      <button type="button" class="btn btn-danger-solid" id="btn-cancel-yes">Sí, cancelar</button>
      <button type="button" class="btn btn-secondary" data-close>No, mantener mi cita</button>
    </div>
  </div>
</div>

<!-- Nota para pedir otro horario -->
<div id="ov-note" class="overlay hidden" role="dialog" aria-modal="true" aria-labelledby="ov-note-title">
  <div class="sheet">
    <div class="sheet-head">
      <h2 id="ov-note-title">Escríbenos qué te queda</h2>
      <button type="button" class="x" data-close aria-label="Cerrar">&times;</button>
    </div>
    <p>El consultorio te contactará para darte otro horario.</p>
    <label for="note-text" class="row-label">Días u horas que te quedan (opcional)</label>
    <textarea id="note-text" maxlength="500" placeholder="Ej.: viernes por la tarde"></textarea>
    <div id="note-error" class="note note-err hidden" role="alert"></div>
    <div class="actions">
      <button type="button" class="btn btn-primary" id="btn-note-send">Enviar</button>
      <button type="button" class="btn btn-secondary" data-close>Cancelar</button>
    </div>
  </div>
</div>

<footer>Med-Sync</footer>

<script>
const TOKEN = __TOKEN_JSON__;
const CANCEL_HOURS = __CANCEL_HOURS__;
const API_PUB = window.location.origin + "/api/v1/appointments/public/";

let appt = null;
let slots = [];
let pickedDay = null;
let pickedSlot = null;

const $ = id => document.getElementById(id);
const show = id => $(id).classList.remove("hidden");
const hide = id => $(id).classList.add("hidden");

// ── Fechas y horas en la zona del consultorio ─────────────────────────────
function tz() { return (appt && appt.clinic_timezone) || "America/Mexico_City"; }
function parts(d, opts) {
  const p = {};
  new Intl.DateTimeFormat("es-MX", Object.assign({ timeZone: tz() }, opts))
    .formatToParts(d).forEach(x => { p[x.type] = x.value; });
  return p;
}
function cap(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s; }
// 13:00 → "1:00 p.m."
function fmtHour(d) {
  const p = parts(new Date(d), { hour: "numeric", minute: "2-digit", hourCycle: "h23" });
  const h = Number(p.hour), m = p.minute;
  return (h % 12 || 12) + ":" + m + " " + (h < 12 ? "a.m." : "p.m.");
}
function fmtDay(d) {
  const p = parts(new Date(d), { weekday: "long", day: "numeric", month: "long" });
  return cap(p.weekday) + " " + p.day + " de " + p.month;
}
function dayKey(d) {
  const p = parts(new Date(d), { year: "numeric", month: "2-digit", day: "2-digit" });
  return p.year + "-" + p.month + "-" + p.day;
}
// "Dr. Axel" → "el Dr. Axel"; "Dra. Ana" → "la Dra. Ana"
function withArticle(name) {
  const low = String(name || "").toLowerCase();
  if (low.startsWith("dra.") || low.startsWith("dra ")) return "la " + name;
  if (low.startsWith("dr.") || low.startsWith("dr ")) return "el " + name;
  return name;
}
function digits(s) { return String(s || "").replace(/\\D/g, ""); }

// ── Contacto con el consultorio ───────────────────────────────────────────
function fillContact() {
  const phone = digits(appt.clinic_phone);
  const wa = digits(appt.clinic_whatsapp) || phone;
  document.querySelectorAll("[data-contact]").forEach(box => {
    box.innerHTML = "";
    if (!phone && !wa) {
      const p = document.createElement("span");
      p.textContent = "Comunícate con el consultorio.";
      box.appendChild(p);
      return;
    }
    if (phone) {
      const a = document.createElement("a");
      a.className = "btn btn-secondary"; a.href = "tel:+52" + phone;
      a.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.7a2 2 0 0 1-.5 2.1L8 9.8a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.7.7a2 2 0 0 1 1.7 2z"/></svg>';
      a.appendChild(document.createTextNode("Llamar al consultorio"));
      box.appendChild(a);
    }
    if (wa) {
      const a = document.createElement("a");
      a.className = "btn btn-whatsapp"; a.target = "_blank"; a.rel = "noopener";
      const msg = "Hola, tengo una cita el " + fmtDay(appt.starts_at) + " a las " + fmtHour(appt.starts_at) + ".";
      a.href = "https://wa.me/52" + wa + "?text=" + encodeURIComponent(msg);
      a.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 11.5a8.4 8.4 0 0 1-12.4 7.4L3 21l2.1-5.4A8.4 8.4 0 1 1 21 11.5z"/></svg>';
      a.appendChild(document.createTextNode("Escribir por WhatsApp"));
      box.appendChild(a);
    }
  });
}

// ── Pintar la cita ────────────────────────────────────────────────────────
const STATUS = {
  scheduled: ["Agendada", "badge-blue"], confirmed: ["Confirmada", "badge-green"],
  in_progress: ["En consulta", "badge-blue"], completed: ["Completada", "badge-green"],
  canceled: ["Cancelada", "badge-red"], canceled_by_patient: ["Cancelada", "badge-red"],
  no_show: ["No asistió", "badge-gray"],
};
const FINAL_TEXT = {
  completed: "Esta cita ya se realizó. ¡Gracias por tu visita!",
  canceled: "El consultorio canceló esta cita. Si quieres otra, comunícate con ellos.",
  canceled_by_patient: "Cancelaste esta cita. Si quieres otra, comunícate con el consultorio.",
  no_show: "Esta cita quedó marcada como no asistida.",
  in_progress: "Tu consulta está en curso.",
};

function setStatus(st) {
  const [label, cls] = STATUS[st] || [st, "badge-gray"];
  const b = $("appt-status"); b.textContent = label; b.className = "badge " + cls;
}

function paintCard() {
  const name = (appt.clinic_name || "").trim();
  if (name) {
    $("clinic-name").textContent = name;
    $("clinic-mark").textContent = name.charAt(0).toUpperCase();
    document.title = "Tu cita — " + name;
  }
  const first = (appt.patient_name || "").trim().split(/\\s+/)[0];
  $("hello").textContent = first ? "Hola, " + first : "Hola";
  $("appt-date").textContent = fmtDay(appt.starts_at);
  $("appt-time").textContent = fmtHour(appt.starts_at) + " a " + fmtHour(appt.ends_at);
  $("appt-doctor").textContent = appt.doctor_display || appt.doctor_name;
  if (appt.reason) { $("appt-reason").textContent = appt.reason; show("row-reason"); }
  else hide("row-reason");
  setStatus(appt.status);
}

function render() {
  paintCard();
  fillContact();
  ["actions", "confirmed-note", "late-box", "final-box", "panel", "done", "action-error"].forEach(hide);
  if (appt.status !== "scheduled") {
    $("final-text").textContent = FINAL_TEXT[appt.status] || "Esta cita ya no se puede modificar.";
    $("hello-sub").textContent = "";
    show("final-box");
  } else {
    show("actions");
    if (appt.patient_confirmed_at) { hide("btn-confirm"); show("confirmed-note"); }
    else show("btn-confirm");
    if (appt.can_cancel === false) {
      hide("btn-cancel");
      const h = CANCEL_HOURS === 1 ? "1 hora" : CANCEL_HOURS + " horas";
      $("late-text").textContent = "Faltan menos de " + h + " para tu cita. Para cancelar o cambiarla, comunícate con el consultorio.";
      show("late-box");
    } else show("btn-cancel");
  }
  hide("state-loading"); hide("state-error"); show("state-appt");
}

function showDone(kind) {
  ["actions", "confirmed-note", "late-box", "final-box", "panel", "action-error"].forEach(hide);
  const box = $("done");
  box.className = "done " + (kind === "cancel" ? "done-cancel" : "done-ok");
  const T = {
    confirm: ["¡Listo! Tu asistencia quedó confirmada.", "Te esperamos el " + fmtDay(appt.starts_at).toLowerCase() + " a las " + fmtHour(appt.starts_at) + "."],
    cancel:  ["Tu cita quedó cancelada.", "Si quieres agendar otra, comunícate con el consultorio."],
    move:    ["¡Listo! Tu cita quedó en el nuevo horario.", fmtDay(appt.starts_at) + " a las " + fmtHour(appt.starts_at) + "."],
    note:    ["Listo, enviamos tu solicitud.", "El consultorio te contactará para darte otro horario."],
  }[kind];
  $("done-title").textContent = T[0];
  $("done-text").textContent = T[1];
  box.querySelector("[data-contact]").classList.toggle("hidden", kind !== "cancel");
  $("hello-sub").textContent = "";
  show("done");
  box.scrollIntoView({ behavior: "smooth", block: "center" });
}

function showError(id, msg) { const el = $(id); el.textContent = msg; el.classList.remove("hidden"); }

async function api(method, url, body) {
  const opts = { method, headers: {} };
  if (body !== undefined) { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(body); }
  const res = await fetch(url, opts);
  let data = {};
  try { data = await res.json(); } catch (_) {}
  if (!res.ok) throw new Error(data.detail && typeof data.detail === "string" ? data.detail : "No se pudo completar. Intenta de nuevo.");
  return data;
}

function busy(btn, on, text) {
  if (on) { btn.dataset.label = btn.innerHTML; btn.disabled = true; btn.textContent = text; }
  else { btn.disabled = false; if (btn.dataset.label) btn.innerHTML = btn.dataset.label; }
}

// ── 1. Confirmar asistencia ───────────────────────────────────────────────
$("btn-confirm").addEventListener("click", async () => {
  const btn = $("btn-confirm");
  hide("action-error");
  busy(btn, true, "Confirmando…");
  try {
    await api("POST", API_PUB + "confirm/" + encodeURIComponent(TOKEN));
    appt.patient_confirmed_at = new Date().toISOString();
    busy(btn, false);
    showDone("confirm");
  } catch (e) {
    busy(btn, false);
    showError("action-error", e.message === "Failed to fetch" ? "Sin conexión. Intenta de nuevo." : e.message);
  }
});

// ── 3. Cancelar (con confirmación) ────────────────────────────────────────
let lastFocus = null;
function openOv(id) {
  lastFocus = document.activeElement;
  show(id);
  const first = $(id).querySelector("textarea, .btn");
  if (first) first.focus();
  document.addEventListener("keydown", onEsc);
}
function closeOv() {
  document.querySelectorAll(".overlay").forEach(o => o.classList.add("hidden"));
  document.removeEventListener("keydown", onEsc);
  if (lastFocus) lastFocus.focus();
}
function onEsc(e) { if (e.key === "Escape") closeOv(); }
document.querySelectorAll(".overlay").forEach(o => {
  o.addEventListener("click", e => { if (e.target === o) closeOv(); });
  o.querySelectorAll("[data-close]").forEach(b => b.addEventListener("click", closeOv));
});

$("btn-cancel").addEventListener("click", () => {
  $("ov-cancel-text").textContent = "Tu cita del " + fmtDay(appt.starts_at).toLowerCase() + " a las " +
    fmtHour(appt.starts_at) + " con " + withArticle(appt.doctor_display || appt.doctor_name) + " se cancelará y el horario quedará libre.";
  openOv("ov-cancel");
});
$("btn-cancel-yes").addEventListener("click", async () => {
  const btn = $("btn-cancel-yes");
  busy(btn, true, "Cancelando…");
  try {
    const data = await api("PUT", API_PUB + encodeURIComponent(TOKEN), { action: "cancel" });
    appt.status = data.status;
    busy(btn, false); closeOv();
    setStatus(appt.status);
    showDone("cancel");
  } catch (e) {
    busy(btn, false); closeOv();
    showError("action-error", e.message === "Failed to fetch" ? "Sin conexión. Intenta de nuevo." : e.message);
  }
});

// ── 2. Pedir otro horario ─────────────────────────────────────────────────
$("btn-other").addEventListener("click", async () => {
  hide("actions"); hide("action-error"); hide("late-box"); hide("confirmed-note");
  show("panel"); show("panel-loading"); hide("panel-empty"); hide("panel-confirm"); hide("panel-times-label");
  $("panel-days").innerHTML = ""; $("panel-times").innerHTML = "";
  pickedDay = pickedSlot = null;
  const today = new Date();
  const end = new Date(today.getTime() + 60 * 86400000);
  const qs = new URLSearchParams({ doctor_id: appt.doctor_id, start_date: dayKey(today), end_date: dayKey(end) });
  try {
    const data = await api("GET", API_PUB + "slots?" + qs);
    const own = new Date(appt.starts_at).getTime();
    slots = (data.slots || []).map(s => ({ s: new Date(s.starts_at), e: new Date(s.ends_at) }))
      .filter(x => x.s.getTime() > Date.now() && x.s.getTime() !== own);
  } catch (_) { slots = []; }
  hide("panel-loading");
  if (!slots.length) { show("panel-empty"); return; }
  const days = [...new Set(slots.map(x => dayKey(x.s)))];
  const box = $("panel-days");
  days.forEach(k => {
    const first = slots.find(x => dayKey(x.s) === k).s;
    const p = parts(first, { weekday: "short", day: "numeric", month: "short" });
    const b = document.createElement("button");
    b.type = "button"; b.className = "day"; b.dataset.day = k; b.setAttribute("aria-pressed", "false");
    b.innerHTML = "<small></small><b></b><small></small>";
    b.children[0].textContent = p.weekday.replace(".", "");
    b.children[1].textContent = p.day;
    b.children[2].textContent = p.month.replace(".", "");
    b.setAttribute("aria-label", fmtDay(first));
    b.addEventListener("click", () => pickDay(k));
    box.appendChild(b);
  });
  pickDay(days[0]);
});

function pickDay(k) {
  pickedDay = k; pickedSlot = null; hide("panel-confirm");
  document.querySelectorAll("#panel-days .day").forEach(b => b.setAttribute("aria-pressed", b.dataset.day === k ? "true" : "false"));
  const list = slots.filter(x => dayKey(x.s) === k);
  $("panel-times-label").textContent = "Horarios libres el " + fmtDay(list[0].s).toLowerCase() + ":";
  show("panel-times-label");
  const box = $("panel-times"); box.innerHTML = "";
  list.forEach(x => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "time"; b.textContent = fmtHour(x.s); b.setAttribute("aria-pressed", "false");
    b.addEventListener("click", () => {
      pickedSlot = x;
      box.querySelectorAll(".time").forEach(t => t.setAttribute("aria-pressed", t === b ? "true" : "false"));
      $("btn-move").textContent = "Cambiar a " + fmtDay(x.s).toLowerCase() + ", " + fmtHour(x.s);
      show("panel-confirm");
      $("panel-confirm").scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
    box.appendChild(b);
  });
}

$("btn-panel-back").addEventListener("click", () => { render(); });

$("btn-move").addEventListener("click", async () => {
  if (!pickedSlot) return;
  const btn = $("btn-move");
  hide("action-error");
  busy(btn, true, "Guardando…");
  try {
    const data = await api("PUT", API_PUB + encodeURIComponent(TOKEN), {
      action: "reschedule", new_starts_at: pickedSlot.s.toISOString(), new_ends_at: pickedSlot.e.toISOString(),
    });
    appt.starts_at = data.starts_at; appt.ends_at = data.ends_at; appt.status = data.status;
    busy(btn, false);
    paintCard();
    showDone("move");
  } catch (e) {
    busy(btn, false);
    showError("action-error", e.message === "Failed to fetch" ? "Sin conexión. Intenta de nuevo." : e.message);
  }
});

$("btn-open-note").addEventListener("click", () => {
  $("note-text").value = ""; hide("note-error");
  openOv("ov-note");
});
$("btn-note-send").addEventListener("click", async () => {
  const btn = $("btn-note-send");
  hide("note-error");
  const note = $("note-text").value.trim();
  if (note.length > 500) { showError("note-error", "La nota puede tener hasta 500 caracteres."); return; }
  busy(btn, true, "Enviando…");
  try {
    await api("POST", API_PUB + "reschedule-request/" + encodeURIComponent(TOKEN), { note: note || null });
    busy(btn, false); closeOv();
    showDone("note");
  } catch (e) {
    busy(btn, false);
    showError("note-error", e.message === "Failed to fetch" ? "Sin conexión. Intenta de nuevo." : e.message);
  }
});

// ── Inicio ────────────────────────────────────────────────────────────────
(async function init() {
  try {
    appt = await api("GET", API_PUB + encodeURIComponent(TOKEN));
    render();
  } catch (e) {
    hide("state-loading");
    $("error-text").textContent = e.message === "Failed to fetch"
      ? "Sin conexión. Revisa tu internet e intenta de nuevo." : e.message;
    show("state-error");
  }
})();
</script>
</body>
</html>"""


@router.get("/appointments/public/{token}", response_class=HTMLResponse, include_in_schema=False)
async def appointment_public_page(token: str):
    # El token va como literal JSON (y sin "<"), para que un enlace alterado no
    # pueda meter código en la página.
    token_js = json.dumps(token).replace("<", "\\u003c").replace(">", "\\u003e")
    html = (
        _HTML
        .replace("__TOKEN_JSON__", token_js)
        .replace("__CANCEL_HOURS__", str(int(settings.PATIENT_CANCEL_HOURS_BEFORE)))
    )
    return HTMLResponse(content=html)
