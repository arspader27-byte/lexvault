// LexVault — shared utilities

function toast(msg, type='success') {
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = msg;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 3000);
}

async function api(path, opts={}) {
  const res = await fetch(path, {
    headers: {'Content-Type': 'application/json'},
    ...opts
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.error || `Request failed: ${res.status}`);
  }
  return res;
}

function formatSize(bytes) {
  if (!bytes) return '—';
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1048576) return `${(bytes/1024).toFixed(0)}KB`;
  return `${(bytes/1048576).toFixed(1)}MB`;
}

function formatDate(iso) {
  if (!iso) return '—';
  try {
    const d = new Date(iso);
    return d.toLocaleDateString('en-US', {year:'numeric', month:'short', day:'numeric'});
  } catch { return iso; }
}

// ── MATTERS PAGE ────────────────────────────────────────────────────────────

async function loadMatters() {
  try {
    const res = await api('/api/matters');
    const matters = await res.json();
    const grid = document.getElementById('matters-grid');
    const empty = document.getElementById('empty-state');
    if (!grid) return;

    if (matters.length === 0) {
      grid.style.display = 'none';
      if (empty) empty.style.display = 'block';
      return;
    }

    grid.innerHTML = matters.map(m => `
      <a href="/matter/${m.id}" class="matter-card">
        <div class="matter-card-number">${m.matter_number || 'No number'}</div>
        <div class="matter-card-name">${escHtml(m.name)}</div>
        <div class="matter-card-client">${escHtml(m.client_name || 'No client')}</div>
        ${m.description ? `<div class="matter-card-desc">${escHtml(m.description)}</div>` : ''}
        <div class="matter-card-stats">
          <div class="matter-card-stat">
            <span class="num">${m.doc_count}</span>
            <span class="lbl">Documents</span>
          </div>
          <div class="matter-card-stat">
            <span class="num">${m.status === 'active' ? '●' : '○'}</span>
            <span class="lbl">${m.status}</span>
          </div>
        </div>
      </a>
    `).join('');
  } catch(e) {
    toast('Failed to load matters: ' + e.message, 'error');
  }
}

function openNewMatterModal() {
  document.getElementById('modal-new-matter').style.display = 'flex';
  setTimeout(() => document.getElementById('new-matter-name').focus(), 100);
}

async function createMatter() {
  const name = document.getElementById('new-matter-name').value.trim();
  if (!name) { toast('Matter name is required', 'error'); return; }
  try {
    const res = await api('/api/matters', {
      method: 'POST',
      body: JSON.stringify({
        name,
        matter_number: document.getElementById('new-matter-number').value.trim(),
        client_name: document.getElementById('new-matter-client').value.trim(),
        description: document.getElementById('new-matter-desc').value.trim(),
      })
    });
    const matter = await res.json();
    window.location.href = `/matter/${matter.id}`;
  } catch(e) {
    toast('Failed to create matter: ' + e.message, 'error');
  }
}

function escHtml(str) {
  if (!str) return '';
  return String(str).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

// Enter key on modal inputs
document.addEventListener('keydown', e => {
  if (e.key === 'Enter' && e.target.closest('#modal-new-matter')) createMatter();
  if (e.key === 'Escape') {
    document.querySelectorAll('.modal-overlay').forEach(m => m.style.display = 'none');
  }
});
