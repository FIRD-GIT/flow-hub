// FLOW Hub applications UI — vanilla JS, calls the real /api/jobs endpoints.
(function () {
  'use strict';

  var API = '/api/jobs';
  var STATUS_COLORS = {
    saved: '#64748b', applied: '#38bdf8', assessment: '#a78bfa',
    interview: '#fbbf24', offer: '#4ade80', rejected: '#f87171', withdrawn: '#94a3b8'
  };

  var tb = document.getElementById('jobs-tbody');
  var detailEl = document.getElementById('detail');
  var statusFilter = document.getElementById('status-filter');
  var countEl = document.getElementById('count');
  var addForm = document.getElementById('add-form');
  var addMsg = document.getElementById('add-msg');

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function escAttr(s) {
    // Escape for use inside double-quoted HTML attribute values.
    return esc(s).replace(/"/g, '&quot;');
  }

  async function api(path, opts) {
    var res = await fetch(API + path, Object.assign({ headers: { 'Content-Type': 'application/json' } }, opts));
    if (!res.ok) {
      var body = null;
      try { body = await res.json(); } catch (e) { /* ignore */ }
      var detail = (body && body.detail) || res.statusText || ('HTTP ' + res.status);
      if (typeof detail !== 'string') detail = JSON.stringify(detail);
      throw new Error(detail);
    }
    var text = await res.text();
    return text ? JSON.parse(text) : null;
  }

  async function loadJobs() {
    var filter = statusFilter.value;
    var query = filter ? '?status=' + encodeURIComponent(filter) : '';
    countEl.textContent = statusFilter.value ? 'filtering…' : 'loading…';
    try {
      var jobs = await api(query);
      countEl.textContent = jobs.length + ' application' + (jobs.length === 1 ? '' : 's');
      renderTable(jobs);
      if (jobs.length > 0) {
        showDetail(jobs[0]);
      } else {
        detailEl.innerHTML = '<p style="color:var(--muted)">No applications found.</p>';
      }
    } catch (err) {
      countEl.textContent = 'error';
      tb.innerHTML = '';
      detailEl.innerHTML = '<p class="err">Failed to load: ' + esc(err.message) + '</p>';
    }
  }

  function renderTable(jobs) {
    tb.innerHTML = '';
    if (!jobs.length) {
      tb.innerHTML = '<tr><td colspan="5" style="color:var(--muted)">No applications found.</td></tr>';
      return;
    }
    jobs.forEach(function (job) {
      var tr = document.createElement('tr');
      tr.dataset.id = job.id;
      tr.innerHTML =
        '<td>' + job.id + '</td>' +
        '<td>' + esc(job.company) + '</td>' +
        '<td>' + esc(job.role) + '</td>' +
        '<td><span class="status-pill" style="background:' + (STATUS_COLORS[job.status] || '#64748b') + ';color:#0f172a">' + esc(job.status) + '</span></td>' +
        '<td>' + esc(job.location) + '</td>';
      tr.addEventListener('click', function () {
        Array.prototype.forEach.call(tb.querySelectorAll('tr'), function (r) { r.classList.remove('selected'); });
        tr.classList.add('selected');
        showDetail(job);
      });
      tb.appendChild(tr);
    });
  }

  function fmtD(v) {
    if (!v) return '—';
    var d = new Date(v);
    return isNaN(d.getTime()) ? esc(v) : d.toLocaleString();
  }

  function showDetail(job) {
    detailEl.innerHTML =
      '<h3>' + esc(job.company) + ' — ' + esc(job.role) + '</h3>' +
      '<div class="field"><span>ID</span><b>' + esc(job.id) + '</b></div>' +
      '<div class="field"><span>Status</span><b>' + esc(job.status) + '</b></div>' +
      '<div class="field"><span>Source</span><b>' + esc(job.source) + '</b></div>' +
      '<div class="field"><span>Date applied</span><b>' + fmtD(job.date_applied) + '</b></div>' +
      '<div class="field"><span>Location</span><b>' + esc(job.location) + '</b></div>' +
      '<div class="field"><span>Salary</span><b>' + esc(job.salary) + '</b></div>' +
      '<div class="field"><span>Interview dates</span><b>' + esc(job.interview_dates) + '</b></div>' +
      '<div class="field"><span>Notes</span><b>' + (job.notes ? esc(job.notes) : '<i>—</i>') + '</b></div>' +
      '<div class="field"><span>Deadline</span><b>' + fmtD(job.deadline) + '</b></div>' +
      '<div class="field"><span>Next action</span><b>' + fmtD(job.next_action_at) + '</b></div>' +
      '<div class="field"><span>Created</span><b>' + fmtD(job.created_at) + '</b></div>' +
      '<div class="field"><span>Updated</span><b>' + fmtD(job.updated_at) + '</b></div>' +
      '<h4>Edit</h4>' +
      '<div class="form-row"><label>Status</label>' +
      '<select id="edit-status">' +
      '<option value="saved"' + (job.status === 'saved' ? ' selected' : '') + '>saved</option>' +
      '<option value="applied"' + (job.status === 'applied' ? ' selected' : '') + '>applied</option>' +
      '<option value="assessment"' + (job.status === 'assessment' ? ' selected' : '') + '>assessment</option>' +
      '<option value="interview"' + (job.status === 'interview' ? ' selected' : '') + '>interview</option>' +
      '<option value="offer"' + (job.status === 'offer' ? ' selected' : '') + '>offer</option>' +
      '<option value="rejected"' + (job.status === 'rejected' ? ' selected' : '') + '>rejected</option>' +
      '<option value="withdrawn"' + (job.status === 'withdrawn' ? ' selected' : '') + '>withdrawn</option>' +
      '</select></div>' +
      '<div class="form-row"><label>Notes</label><textarea id="edit-notes" rows="3">' + esc(job.notes || '') + '</textarea></div>' +
      '<div class="row">' +
      '<div class="form-row"><label>Location</label><input id="edit-location" value="' + escAttr(job.location || '') + '"></div>' +
      '<div class="form-row"><label>Salary</label><input id="edit-salary" value="' + escAttr(job.salary || '') + '"></div>' +
      '</div>' +
      '<button id="save" class="primary">Save changes</button> ' +
      '<span id="edit-msg" class="msg"></span>';

    var msg = document.getElementById('edit-msg');
    document.getElementById('save').addEventListener('click', async function () {
      var body = {
        status: document.getElementById('edit-status').value,
        notes: document.getElementById('edit-notes').value || null,
        location: document.getElementById('edit-location').value || null,
        salary: document.getElementById('edit-salary').value || null
      };
      try {
        await api('/' + job.id, { method: 'PATCH', body: JSON.stringify(body) });
        msg.textContent = 'Saved.';
        msg.className = 'msg ok';
        loadJobs();
      } catch (err) {
        msg.textContent = 'Error: ' + err.message;
        msg.className = 'msg err';
      }
    });
  }

  statusFilter.addEventListener('change', loadJobs);
  document.getElementById('refresh').addEventListener('click', loadJobs);

  addForm.addEventListener('submit', async function (e) {
    e.preventDefault();
    addMsg.className = 'msg';
    addMsg.textContent = 'Saving…';
    var data = {
      company: addForm.company.value.trim(),
      role: addForm.role.value.trim(),
      status: addForm.status.value,
      source: addForm.source.value.trim() || 'manual',
      location: addForm.location.value.trim() || null,
      salary: addForm.salary.value.trim() || null,
      notes: addForm.notes.value.trim() || null
    };
    try {
      await api('', { method: 'POST', body: JSON.stringify(data) });
      addMsg.textContent = 'Added.';
      addMsg.className = 'msg ok';
      addForm.reset();
      loadJobs();
    } catch (err) {
      addMsg.textContent = 'Error: ' + err.message;
      addMsg.className = 'msg err';
    }
  });

  loadJobs();
})();