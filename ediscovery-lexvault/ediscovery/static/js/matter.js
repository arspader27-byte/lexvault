// LexVault — Matter page

let matterId = null;
let currentPage = 1;
let totalDocs = 0;
let selectedDocs = new Set();
let activeFilters = {};
let searchTimeout = null;
let pendingFiles = [];

function initMatterPage(id) {
  matterId = id;
  loadStats();
  loadTags();
  refreshDocuments();
  setupDragDrop();

  // Filter chips
  document.querySelectorAll('.filter-chip').forEach(chip => {
    chip.addEventListener('click', () => {
      const filter = chip.dataset.filter;
      const value = chip.dataset.value;
      document.querySelectorAll(`.filter-chip[data-filter="${filter}"]`).forEach(c => c.classList.remove('active'));
      chip.classList.add('active');
      if (value) activeFilters[filter] = value;
      else delete activeFilters[filter];
      currentPage = 1;
      refreshDocuments();
    });
  });
}

// ── STATS ──────────────────────────────────────────────────────────────────

async function loadStats() {
  try {
    const res = await api(`/api/matters/${matterId}/stats`);
    const s = await res.json();
    document.getElementById('stat-total').textContent = s.total;
    document.getElementById('stat-responsive').textContent = s.responsive;
    document.getElementById('stat-privileged').textContent = s.privileged;
    document.getElementById('stat-duplicates').textContent = s.duplicates;
    document.getElementById('stat-processing').textContent = s.processing;
    document.getElementById('stat-progress').textContent = s.review_progress + '%';
    document.getElementById('progress-fill').style.width = s.review_progress + '%';
    if (s.processing > 0) setTimeout(loadStats, 5000); // Poll while processing
  } catch(e) { /* silent */ }
}

// ── DOCUMENTS ──────────────────────────────────────────────────────────────

async function refreshDocuments() {
  const search = document.getElementById('search-input')?.value || '';
  const sort = document.getElementById('sort-select')?.value || 'doc_date';
  const excludeDupes = document.getElementById('exclude-dupes')?.checked;
  const dateFrom = document.getElementById('date-from')?.value;
  const dateTo = document.getElementById('date-to')?.value;

  document.getElementById('search-clear').style.display = search ? 'block' : 'none';

  const params = new URLSearchParams({
    page: currentPage,
    per_page: 50,
    sort_by: sort,
  });
  if (search) params.set('q', search);
  if (excludeDupes) params.set('exclude_duplicates', 'true');
  if (dateFrom) params.set('date_from', dateFrom);
  if (dateTo) params.set('date_to', dateTo);
  Object.entries(activeFilters).forEach(([k,v]) => params.set(k, v));

  try {
    const res = await api(`/api/matters/${matterId}/documents?${params}`);
    const data = await res.json();
    totalDocs = data.total;
    renderDocuments(data.documents);
    renderPagination(data.total, data.page, data.per_page);
    document.getElementById('doc-count').textContent = `${data.total.toLocaleString()} document${data.total !== 1 ? 's' : ''}`;
  } catch(e) {
    document.getElementById('doc-list').innerHTML = `<div class="loading-state">Error loading documents: ${escHtml(e.message)}</div>`;
  }
}

function renderDocuments(docs) {
  const list = document.getElementById('doc-list');
  if (docs.length === 0) {
    list.innerHTML = `
      <div class="doc-list-header"><span></span><span>Document</span><span>Custodian</span><span>Type</span><span>Status</span><span>Response</span></div>
      <div class="loading-state">No documents match the current filters.</div>`;
    return;
  }

  const header = `<div class="doc-list-header">
    <span><input type="checkbox" id="select-all" onchange="toggleSelectAll(this.checked)"></span>
    <span>Document</span><span>Custodian / Date</span><span>Type</span><span>Review</span><span>Responsive</span>
  </div>`;

  const rows = docs.map(doc => {
    const highlight = doc._highlights?.extracted_text?.[0] || doc._highlights?.subject?.[0] || '';
    const tagDots = (doc.tags || []).map(t => `<span class="tag-dot" style="background:${t.color}" title="${escHtml(t.name)}"></span>`).join('');
    return `<div class="doc-row ${doc.is_duplicate ? 'is-duplicate' : ''} ${selectedDocs.has(doc.id) ? 'selected' : ''}" data-id="${doc.id}">
      <input type="checkbox" class="doc-check" ${selectedDocs.has(doc.id) ? 'checked' : ''}
             onchange="toggleSelect('${doc.id}', this.checked)" onclick="e=>e.stopPropagation()">
      <div class="doc-main" onclick="openDoc('${doc.id}')">
        <div class="doc-filename">
          <a href="/matter/${matterId}/review/${doc.id}">${escHtml(doc.original_filename)}</a>
          ${doc.is_duplicate ? '<span class="meta-chip duplicate-badge" style="margin-left:6px">DUP</span>' : ''}
          <span class="doc-tags-inline" style="margin-left:4px">${tagDots}</span>
        </div>
        ${doc.subject ? `<div class="doc-subject">${escHtml(doc.subject)}</div>` : ''}
        ${highlight ? `<div class="doc-highlight">${highlight}</div>` : ''}
      </div>
      <div class="doc-meta">
        <div>${escHtml(doc.custodian || '—')}</div>
        <div>${formatDate(doc.doc_date)}</div>
      </div>
      <div><span class="doc-type">${(doc.file_type || '?').toUpperCase()}</span></div>
      <div><span class="status-badge status-${doc.review_status}">${formatStatus(doc.review_status)}</span></div>
      <div>${doc.responsiveness ? `<span class="resp-badge resp-${doc.responsiveness}">${formatResp(doc.responsiveness)}</span>` : '—'}</div>
    </div>`;
  }).join('');

  list.innerHTML = header + rows;
}

function formatStatus(s) {
  return {reviewed:'Reviewed', unreviewed:'Unreviewed', needs_review:'Needs Review'}[s] || s || '—';
}
function formatResp(r) {
  return {responsive:'Responsive', non_responsive:'Non-Resp', unknown:'Unknown'}[r] || r || '—';
}

function openDoc(id) { window.location.href = `/matter/${matterId}/review/${id}`; }

// ── SELECTION ──────────────────────────────────────────────────────────────

function toggleSelect(id, checked) {
  if (checked) selectedDocs.add(id);
  else selectedDocs.delete(id);
  updateBulkBar();
}

function toggleSelectAll(checked) {
  document.querySelectorAll('.doc-check').forEach(cb => {
    const row = cb.closest('.doc-row');
    if (row) {
      const id = row.dataset.id;
      if (checked) selectedDocs.add(id);
      else selectedDocs.delete(id);
      cb.checked = checked;
      row.classList.toggle('selected', checked);
    }
  });
  updateBulkBar();
}

function updateBulkBar() {
  const bar = document.getElementById('bulk-bar');
  const count = document.getElementById('bulk-count');
  if (selectedDocs.size > 0) {
    bar.style.display = 'flex';
    count.textContent = `${selectedDocs.size} selected`;
  } else {
    bar.style.display = 'none';
  }
}

function clearSelection() {
  selectedDocs.clear();
  document.querySelectorAll('.doc-check').forEach(cb => { cb.checked = false; });
  document.querySelectorAll('.doc-row').forEach(r => r.classList.remove('selected'));
  document.getElementById('select-all').checked = false;
  updateBulkBar();
}

async function bulkAction(action, value) {
  if (selectedDocs.size === 0) return;
  try {
    await api(`/api/matters/${matterId}/bulk`, {
      method: 'POST',
      body: JSON.stringify({doc_ids: [...selectedDocs], action, value})
    });
    toast(`Updated ${selectedDocs.size} documents`);
    clearSelection();
    refreshDocuments();
    loadStats();
  } catch(e) { toast('Bulk update failed: ' + e.message, 'error'); }
}

// ── SEARCH ─────────────────────────────────────────────────────────────────

function debounceSearch() {
  clearTimeout(searchTimeout);
  searchTimeout = setTimeout(() => { currentPage = 1; refreshDocuments(); }, 400);
}

function clearSearch() {
  document.getElementById('search-input').value = '';
  document.getElementById('search-clear').style.display = 'none';
  currentPage = 1;
  refreshDocuments();
}

// ── PAGINATION ─────────────────────────────────────────────────────────────

function renderPagination(total, page, perPage) {
  const totalPages = Math.ceil(total / perPage);
  const el = document.getElementById('pagination');
  if (totalPages <= 1) { el.innerHTML = ''; return; }

  let btns = '';
  const maxVisible = 7;
  let start = Math.max(1, page - 3), end = Math.min(totalPages, page + 3);
  if (page <= 4) end = Math.min(maxVisible, totalPages);
  if (page >= totalPages - 3) start = Math.max(1, totalPages - maxVisible + 1);

  if (page > 1) btns += `<button class="page-btn" onclick="goPage(${page-1})">‹</button>`;
  if (start > 1) btns += `<button class="page-btn" onclick="goPage(1)">1</button>${start > 2 ? '<span style="padding:0 4px;color:var(--ink-faint)">…</span>' : ''}`;
  for (let i = start; i <= end; i++)
    btns += `<button class="page-btn${i===page?' active':''}" onclick="goPage(${i})">${i}</button>`;
  if (end < totalPages) btns += `${end < totalPages-1 ? '<span style="padding:0 4px;color:var(--ink-faint)">…</span>' : ''}<button class="page-btn" onclick="goPage(${totalPages})">${totalPages}</button>`;
  if (page < totalPages) btns += `<button class="page-btn" onclick="goPage(${page+1})">›</button>`;

  el.innerHTML = btns + `<span class="page-info">${((page-1)*perPage+1).toLocaleString()}–${Math.min(page*perPage, total).toLocaleString()} of ${total.toLocaleString()}</span>`;
}

function goPage(p) { currentPage = p; refreshDocuments(); window.scrollTo(0,0); }

// ── TAGS ───────────────────────────────────────────────────────────────────

let allTags = [];

async function loadTags() {
  try {
    const res = await api(`/api/matters/${matterId}/tags`);
    allTags = await res.json();
    renderTagFilters();
    renderTagModal();
  } catch(e) { /* silent */ }
}

function renderTagFilters() {
  const el = document.getElementById('tag-filters');
  if (!el) return;
  el.innerHTML = allTags.map(t => `
    <button class="tag-filter-chip" data-tag-id="${t.id}"
            style="background:${t.color}20;border-color:${t.color};color:${t.color}"
            onclick="toggleTagFilter('${t.id}', this)">${escHtml(t.name)}</button>
  `).join('');
}

function toggleTagFilter(tagId, el) {
  el.classList.toggle('active');
  const active = [...document.querySelectorAll('.tag-filter-chip.active')].map(c => c.dataset.tagId);
  if (active.length) activeFilters.tags = active;
  else delete activeFilters.tags;
  currentPage = 1;
  refreshDocuments();
}

function renderTagModal() {
  const el = document.getElementById('tag-list-modal');
  if (!el) return;
  el.innerHTML = allTags.map(t => `
    <div class="tag-list-item">
      <span class="tag-list-color" style="background:${t.color}"></span>
      <span class="tag-list-name">${escHtml(t.name)}</span>
      <button class="btn btn-xs" onclick="deleteTag('${t.id}')">Delete</button>
    </div>
  `).join('');
}

function openTagModal() {
  document.getElementById('modal-tag').style.display = 'flex';
}

async function createTag() {
  const name = document.getElementById('new-tag-name').value.trim();
  const color = document.getElementById('new-tag-color').value;
  if (!name) return;
  try {
    await api(`/api/matters/${matterId}/tags`, {
      method: 'POST', body: JSON.stringify({name, color})
    });
    document.getElementById('new-tag-name').value = '';
    await loadTags();
    toast('Tag created');
  } catch(e) { toast('Failed: ' + e.message, 'error'); }
}

async function deleteTag(tagId) {
  if (!confirm('Delete this tag? It will be removed from all documents.')) return;
  try {
    await api(`/api/matters/${matterId}/tags/${tagId}`, {method: 'DELETE'});
    await loadTags();
    toast('Tag deleted');
  } catch(e) { toast('Failed: ' + e.message, 'error'); }
}

// ── UPLOAD ─────────────────────────────────────────────────────────────────

function openUploadModal() {
  document.getElementById('modal-upload').style.display = 'flex';
}

function setupDragDrop() {
  const zone = document.getElementById('drop-zone');
  if (!zone) return;
  zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('drag-over'); });
  zone.addEventListener('dragleave', () => zone.classList.remove('drag-over'));
  zone.addEventListener('drop', e => {
    e.preventDefault();
    zone.classList.remove('drag-over');
    handleFileSelect(e.dataTransfer.files);
  });
}

function handleFileSelect(files) {
  pendingFiles = [...pendingFiles, ...files];
  renderUploadQueue();
  document.getElementById('upload-btn').disabled = pendingFiles.length === 0;
}

function renderUploadQueue() {
  const el = document.getElementById('upload-queue');
  el.innerHTML = pendingFiles.map((f, i) => `
    <div class="upload-item" id="upload-item-${i}">
      <span class="upload-item-name">${escHtml(f.name)}</span>
      <span class="upload-item-size">${formatSize(f.size)}</span>
      <span class="upload-item-status" id="upload-status-${i}">⏳</span>
      <button class="upload-item-remove" onclick="removePending(${i})">✕</button>
    </div>
  `).join('');
}

function removePending(i) {
  pendingFiles.splice(i, 1);
  renderUploadQueue();
  document.getElementById('upload-btn').disabled = pendingFiles.length === 0;
}

async function startUpload() {
  if (pendingFiles.length === 0) return;
  const custodian = document.getElementById('upload-custodian').value.trim();
  const btn = document.getElementById('upload-btn');
  btn.disabled = true;
  btn.textContent = 'Uploading…';

  const formData = new FormData();
  pendingFiles.forEach(f => formData.append('files', f));
  if (custodian) formData.append('custodian', custodian);

  try {
    const res = await fetch(`/api/matters/${matterId}/upload`, {method:'POST', body: formData});
    if (!res.ok) throw new Error('Upload failed');
    const data = await res.json();
    toast(`${data.count} file${data.count!==1?'s':''} uploaded and processing`);
    pendingFiles = [];
    renderUploadQueue();
    document.getElementById('modal-upload').style.display = 'none';
    refreshDocuments();
    setTimeout(loadStats, 2000);
    setTimeout(loadStats, 8000);
  } catch(e) {
    toast('Upload failed: ' + e.message, 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = 'Upload Files';
  }
}

// ── EXPORT / PRODUCE ───────────────────────────────────────────────────────

async function exportCSV() {
  window.location.href = `/api/matters/${matterId}/export/csv`;
}

function openProduceModal() {
  document.getElementById('modal-produce').style.display = 'flex';
}

async function createProduction() {
  const body = {
    name: document.getElementById('prod-name').value.trim() || 'Production',
    bates_prefix: document.getElementById('prod-prefix').value.trim() || 'PROD',
    bates_start: parseInt(document.getElementById('prod-start').value) || 1,
    scope: document.getElementById('prod-scope').value,
  };

  const btn = event.target;
  btn.textContent = 'Generating…';
  btn.disabled = true;

  try {
    const res = await fetch(`/api/matters/${matterId}/produce`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.error || 'Production failed');
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = `production_${body.bates_prefix}.zip`;
    a.click();
    URL.revokeObjectURL(url);
    document.getElementById('modal-produce').style.display = 'none';
    toast('Production package downloaded');
  } catch(e) {
    toast('Production failed: ' + e.message, 'error');
  } finally {
    btn.textContent = 'Generate Production';
    btn.disabled = false;
  }
}

function escHtml(str) {
  if (!str) return '';
  return String(str).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}
