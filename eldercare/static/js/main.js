// ═══════════════════════════════════════════════
//  ELDERCARE PRO — MAIN JS
// ═══════════════════════════════════════════════

// ─── LIVE CLOCK ─────────────────────────────────
function updateClock() {
  const el = document.getElementById('topbarTime');
  if (!el) return;
  const now = new Date();
  el.textContent = now.toLocaleTimeString('en-IN', {hour:'2-digit', minute:'2-digit', hour12:true})
    + ' · ' + now.toLocaleDateString('en-IN', {day:'2-digit', month:'short'});
}
updateClock();
setInterval(updateClock, 1000);

// ─── NOTIFICATION PANEL ─────────────────────────
function toggleNotifPanel() {
  const panel = document.getElementById('notifPanel');
  if (!panel) return;
  const isOpen = panel.style.display !== 'none';
  panel.style.display = isOpen ? 'none' : 'block';
  if (!isOpen) loadNotifications();
}

function loadNotifications() {
  const list = document.getElementById('notifList');
  if (!list) return;
  fetch('/api/notifications')
    .then(r => r.json())
    .then(data => {
      if (!data.length) {
        list.innerHTML = '<p class="np-empty">All caught up! ✓</p>';
        return;
      }
      list.innerHTML = data.map(n => `
        <div class="notif-item notif-${n.type}" style="padding:12px 16px; border-bottom:1px solid rgba(255,255,255,0.05)">
          <div class="ni-msg" style="font-size:12px; font-weight:600; margin-bottom:3px">${n.message}</div>
          <div class="ni-time" style="font-size:10px; color:#7a8099">${(n.timestamp||'').slice(0,16)}</div>
        </div>
      `).join('');
      const badge = document.getElementById('notifBadge');
      if (badge) { badge.textContent = data.length; badge.style.display = 'flex'; }
    })
    .catch(() => { list.innerHTML = '<p class="np-empty">Could not load notifications.</p>'; });
}

function markAllRead() {
  fetch('/caregiver/notifications/read', { method: 'POST' })
    .then(() => {
      document.querySelectorAll('.notif-unread').forEach(n => n.classList.remove('notif-unread'));
      const badge = document.getElementById('notifBadge');
      if (badge) badge.style.display = 'none';
      const list = document.getElementById('notifList');
      if (list) list.innerHTML = '<p class="np-empty">All caught up! ✓</p>';
    });
}

// Poll for unread count every 30s
function pollNotifications() {
  fetch('/api/notifications')
    .then(r => r.json())
    .then(data => {
      const badge = document.getElementById('notifBadge');
      if (!badge) return;
      if (data.length > 0) {
        badge.textContent = data.length;
        badge.style.display = 'flex';
      } else {
        badge.style.display = 'none';
      }
    })
    .catch(() => {});
}
setTimeout(pollNotifications, 3000);
setInterval(pollNotifications, 30000);

// Close notif panel on outside click
document.addEventListener('click', e => {
  const panel = document.getElementById('notifPanel');
  const bell  = document.getElementById('notifBell');
  if (panel && !panel.contains(e.target) && !bell.contains(e.target)) {
    panel.style.display = 'none';
  }
});

// ─── FLASH AUTO-DISMISS ──────────────────────────
document.querySelectorAll('.flash').forEach(f => {
  setTimeout(() => {
    f.style.transition = 'opacity 0.5s';
    f.style.opacity = '0';
    setTimeout(() => f.remove(), 500);
  }, 4000);
});

// ─── SIDEBAR OVERLAY CLOSE ───────────────────────
document.addEventListener('click', e => {
  const sidebar = document.getElementById('sidebar');
  if (!sidebar) return;
  if (window.innerWidth <= 900 &&
      sidebar.classList.contains('open') &&
      !sidebar.contains(e.target) &&
      !e.target.classList.contains('sidebar-toggle')) {
    sidebar.classList.remove('open');
  }
});

// ─── FORM VALIDATION HELPERS ─────────────────────
document.querySelectorAll('input[type=number]').forEach(inp => {
  inp.addEventListener('blur', () => {
    const min = parseFloat(inp.min);
    const max = parseFloat(inp.max);
    const val = parseFloat(inp.value);
    if (inp.value && !isNaN(val)) {
      if (!isNaN(min) && val < min) { inp.value = min; showInputWarning(inp, `Min value is ${min}`); }
      if (!isNaN(max) && val > max) { inp.value = max; showInputWarning(inp, `Max value is ${max}`); }
    }
  });
});

function showInputWarning(inp, msg) {
  let warn = inp.nextElementSibling;
  if (!warn || !warn.classList.contains('input-warn')) {
    warn = document.createElement('span');
    warn.className = 'input-warn';
    warn.style.cssText = 'font-size:11px;color:#facc15;display:block;margin-top:3px;';
    inp.parentNode.insertBefore(warn, inp.nextSibling);
  }
  warn.textContent = '⚠️ ' + msg;
  setTimeout(() => warn.remove(), 3000);
}

// ─── CONFIRM ON DANGEROUS ACTIONS ───────────────
document.querySelectorAll('[data-confirm]').forEach(btn => {
  btn.addEventListener('click', e => {
    if (!confirm(btn.dataset.confirm)) e.preventDefault();
  });
});

// ─── ANIMATE METRIC NUMBERS ─────────────────────
function animateCount(el, target, suffix='') {
  let current = 0;
  const step = target / 40;
  const timer = setInterval(() => {
    current += step;
    if (current >= target) { current = target; clearInterval(timer); }
    el.textContent = Math.round(current) + suffix;
  }, 25);
}

document.querySelectorAll('.metric-val').forEach(el => {
  const text = el.textContent.trim();
  const num = parseFloat(text);
  if (!isNaN(num) && num > 0 && !text.includes('/')) {
    const suffix = text.replace(num.toString(), '');
    el.textContent = '0' + suffix;
    setTimeout(() => animateCount(el, num, suffix), 300);
  }
});

// ─── SOS ACK ─────────────────────────────────────
function ackSOS(id, btn) {
  fetch('/caregiver/acknowledge_sos/' + id, { method: 'POST' })
    .then(r => r.json())
    .then(() => {
      btn.closest('.sos-alert-banner').style.transition = 'opacity 0.4s';
      btn.closest('.sos-alert-banner').style.opacity = '0';
      setTimeout(() => btn.closest('.sos-alert-banner').remove(), 400);
    });
}

// ─── DARK TOOLTIP ────────────────────────────────
document.querySelectorAll('[data-tip]').forEach(el => {
  el.style.position = 'relative';
  el.addEventListener('mouseenter', () => {
    const tip = document.createElement('div');
    tip.className = '_tip';
    tip.textContent = el.dataset.tip;
    tip.style.cssText = 'position:absolute;bottom:calc(100%+6px);left:50%;transform:translateX(-50%);background:#1a2235;border:1px solid rgba(255,255,255,0.12);padding:5px 10px;border-radius:6px;font-size:11px;white-space:nowrap;z-index:999;pointer-events:none;color:#e8eaf0;';
    el.appendChild(tip);
  });
  el.addEventListener('mouseleave', () => {
    el.querySelector('._tip')?.remove();
  });
});

console.log('%c❤️ ElderCare Pro — Loaded', 'color:#4f9cf9;font-weight:800;font-size:14px;');

// ─── TEXT MAGNIFIER ──────────────────────────────
let currentZoomIndex = parseInt(localStorage.getItem('elderZoom') || '1');
const zoomLevels = [0.9, 1.0, 1.15, 1.3];
function applyZoom() {
  document.body.style.zoom = zoomLevels[currentZoomIndex];
  localStorage.setItem('elderZoom', currentZoomIndex);
}
function changeTextSize(dir) {
  if (dir === 0) currentZoomIndex = 1;
  else currentZoomIndex = Math.max(0, Math.min(zoomLevels.length - 1, currentZoomIndex + dir));
  applyZoom();
}
applyZoom();

// ─── STICKY SOS ──────────────────────────────────
function triggerStickySOS() {
  if(confirm("🚨 EMERGENCY: Trigger SOS Alert? This will immediately notify your caregiver!")) {
    const btn = document.getElementById('stickySosBtn');
    if (btn) btn.innerHTML = "Sending...";
    
    const sendSOS = (lat, lng) => {
      fetch('/senior/sos', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ lat, lng })
      }).then(() => {
        alert("SOS Alert Sent Successfully.");
        if (btn) btn.innerHTML = '<span class="sticky-sos-icon">🚨</span><span class="sticky-sos-text">SOS Sent</span>';
      });
    };

    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        pos => sendSOS(pos.coords.latitude, pos.coords.longitude),
        () => sendSOS(null, null)
      );
    } else {
      sendSOS(null, null);
    }
  }
}
