// LexVault — Review page

async function saveField(field, value) {
  try {
    await api(`/api/matters/${MATTER_ID}/documents/${DOC_ID}`, {
      method: 'PATCH',
      body: JSON.stringify({[field]: value})
    });
    toast('Saved');
  } catch(e) { toast('Save failed: ' + e.message, 'error'); }
}

// Coding buttons
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.code-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
      const field = btn.dataset.field;
      const value = btn.dataset.value;

      // Toggle off if already active
      const wasActive = btn.classList.contains('active');
      document.querySelectorAll(`.code-btn[data-field="${field}"]`).forEach(b => b.classList.remove('active'));
      if (!wasActive) btn.classList.add('active');

      const newVal = wasActive ? null : value;
      await saveField(field, newVal);

      // Show/hide privilege basis textarea
      if (field === 'privilege_status') {
        const section = document.getElementById('priv-basis-section');
        if (section) {
          section.style.display = ['privileged','work_product','redact'].includes(newVal) ? 'block' : 'none';
        }
      }
    });
  });

  // Keyboard shortcuts
  document.addEventListener('keydown', e => {
    if (e.target.tagName === 'TEXTAREA' || e.target.tagName === 'INPUT') return;
    switch(e.key) {
      case 'ArrowRight': case 'n': {
        const next = document.querySelector('.nav-arrow:not(.disabled):last-of-type');
        if (next && next.href) window.location.href = next.href;
        break;
      }
      case 'ArrowLeft': case 'p': {
        const prev = document.querySelector('.nav-arrow:not(.disabled):first-of-type');
        if (prev && prev.href) window.location.href = prev.href;
        break;
      }
      case 'r': clickCodeBtn('review_status', 'reviewed'); break;
      case 'u': clickCodeBtn('review_status', 'unreviewed'); break;
      case '1': clickCodeBtn('responsiveness', 'responsive'); break;
      case '2': clickCodeBtn('responsiveness', 'non_responsive'); break;
      case '3': clickCodeBtn('privilege_status', 'privileged'); break;
    }
  });

  // Poll for processing status if pending
  const statusEl = document.querySelector('.meta-val.status-pending, .meta-val.status-processing');
  if (statusEl) {
    pollProcessingStatus();
  }
});

function clickCodeBtn(field, value) {
  const btn = document.querySelector(`.code-btn[data-field="${field}"][data-value="${value}"]`);
  if (btn) btn.click();
}

async function addTag(tagId) {
  if (!tagId) return;
  try {
    const res = await api(`/api/matters/${MATTER_ID}/documents/${DOC_ID}/tags`, {
      method: 'POST',
      body: JSON.stringify({tag_id: tagId})
    });
    const doc = await res.json();
    renderDocTags(doc.tags);
    toast('Tag added');
  } catch(e) { toast('Failed: ' + e.message, 'error'); }
}

async function removeTag(tagId) {
  try {
    const res = await api(`/api/matters/${MATTER_ID}/documents/${DOC_ID}/tags/${tagId}`, {
      method: 'DELETE'
    });
    const doc = await res.json();
    renderDocTags(doc.tags);
    toast('Tag removed');
  } catch(e) { toast('Failed: ' + e.message, 'error'); }
}

function renderDocTags(tags) {
  const el = document.getElementById('doc-tags');
  if (!el) return;
  el.innerHTML = tags.map(t => `
    <span class="tag-pill" style="background:${t.color}20;border-color:${t.color};color:${t.color}" data-tag-id="${t.id}">
      ${escHtml(t.name)}
      <button onclick="removeTag('${t.id}')" class="tag-remove">✕</button>
    </span>
  `).join('');
}

async function pollProcessingStatus() {
  try {
    const res = await api(`/api/matters/${MATTER_ID}/documents/${DOC_ID}/status`);
    const data = await res.json();
    if (data.status === 'complete') {
      window.location.reload();
    } else if (data.status === 'error') {
      const el = document.querySelector('.meta-val[class*="status-"]');
      if (el) { el.textContent = 'error'; el.className = 'meta-val status-error'; }
    } else {
      setTimeout(pollProcessingStatus, 3000);
    }
  } catch(e) {
    setTimeout(pollProcessingStatus, 5000);
  }
}

function escHtml(str) {
  if (!str) return '';
  return String(str).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}
