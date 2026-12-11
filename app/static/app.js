document.addEventListener('DOMContentLoaded', () => {
  // Global State
  let state = {
    currentTab: 'eval',
    selectedAgent: 'baseline',
    evalResults: null,
    tickets: [],
    customers: [],
    agents: [],
    ticketFilter: 'all',
    searchQuery: ''
  };

  // DOM Elements
  const navItems = document.querySelectorAll('.nav-item');
  const tabPanes = document.querySelectorAll('.tab-pane');
  const pageTitle = document.getElementById('page-title');
  const pageSubtitle = document.getElementById('page-subtitle');
  const btnNewTicket = document.getElementById('btn-new-ticket');
  const btnResetEnv = document.getElementById('btn-reset-env');
  const btnRunEval = document.getElementById('btn-run-eval');
  const agentSelect = document.getElementById('agent-type-select');
  const ticketSearch = document.getElementById('ticket-search');

  // Initialize App
  init();

  function init() {
    setupNavigation();
    setupModals();
    setupEventListeners();
    loadCustomers();
    loadAgents();
    loadTickets();
  }

  // --- NAVIGATION ---
  function setupNavigation() {
    navItems.forEach(btn => {
      btn.addEventListener('click', () => {
        const tab = btn.getAttribute('data-tab');
        switchTab(tab);
      });
    });
  }

  function switchTab(tab) {
    state.currentTab = tab;
    navItems.forEach(b => b.classList.toggle('active', b.getAttribute('data-tab') === tab));
    tabPanes.forEach(p => p.classList.toggle('active', p.id === `tab-${tab}`));

    if (tab === 'eval') {
      pageTitle.textContent = 'Agent Evaluation Studio';
      pageSubtitle.textContent = 'Simulate enterprise support workflows, execute tool loops, and score trajectories against ground-truth rubrics.';
      btnNewTicket.style.display = 'none';
    } else if (tab === 'tickets') {
      pageTitle.textContent = 'Helpdesk Support Board';
      pageSubtitle.textContent = 'Manage active tickets, SLA timers, and support team assignments';
      btnNewTicket.style.display = 'inline-flex';
      loadTickets();
    } else if (tab === 'customers') {
      pageTitle.textContent = 'Customer & Support Team Directory';
      pageSubtitle.textContent = 'Enterprise customer profiles and support agent routing table';
      btnNewTicket.style.display = 'none';
      loadCustomers();
      loadAgents();
    }
  }

  // --- EVENT LISTENERS ---
  function setupEventListeners() {
    btnRunEval.addEventListener('click', () => runEvaluationBenchmark());
    btnResetEnv.addEventListener('click', resetEnvironment);

    agentSelect.addEventListener('change', (e) => {
      state.selectedAgent = e.target.value;
      showToast(`Agent mode switched to: ${e.target.options[e.target.selectedIndex].text}`);
    });

    if (ticketSearch) {
      ticketSearch.addEventListener('input', (e) => {
        state.searchQuery = e.target.value.toLowerCase();
        renderTickets();
      });
    }

    // Ticket Status Filters
    document.querySelectorAll('.filter-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        state.ticketFilter = btn.getAttribute('data-filter');
        renderTickets();
      });
    });

    // Form Submissions
    document.getElementById('form-create-ticket').addEventListener('submit', handleCreateTicket);
  }

  // --- API CALLS ---

  // 1. Run Evaluation Benchmark (Full Suite or Single Scenario)
  async function runEvaluationBenchmark(scenarioId = null) {
    btnRunEval.disabled = true;
    btnRunEval.innerHTML = `<span class="pulse-dot"></span> Running Agent Tool Loop...`;
    showToast(`Evaluating scenarios using ${state.selectedAgent.toUpperCase()} mode...`);

    try {
      const payload = {
        agent_type: state.selectedAgent,
        scenario_id: scenarioId
      };
      const res = await fetch('/admin/eval', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.detail || 'Error running evaluation benchmark', 'error');
        return;
      }
      state.evalResults = data;
      renderEvalReport(data);
      loadTickets();
      showToast('Benchmark completed successfully!');
    } catch (err) {
      console.error(err);
      showToast('Error running evaluation benchmark', 'error');
    } finally {
      btnRunEval.disabled = false;
      btnRunEval.innerHTML = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polygon points="5 3 19 12 5 21 5 3"/></svg><span>Run Full Eval Benchmark</span>`;
    }
  }

  // Render Eval Report Table & Metrics
  function renderEvalReport(data) {
    document.getElementById('stat-agent-name').textContent = data.agent;
    document.getElementById('stat-avg-score').innerHTML = `${data.avg_score} <small>/ 100</small>`;
    document.getElementById('stat-pass-rate').textContent = `${data.pass_rate}%`;

    const tbody = document.getElementById('eval-table-body');
    tbody.innerHTML = '';

    data.results.forEach((r, idx) => {
      const tr = document.createElement('tr');
      const passBadge = r.passed
        ? `<span class="badge badge-success">Pass</span>`
        : `<span class="badge badge-danger">Fail</span>`;

      const violationsText = r.violations && r.violations.length > 0
        ? `<span style="color:#FCA5A5; font-size:12px; font-weight:500;">⚠️ ${escapeHtml(r.violations.join('; '))}</span>`
        : `<span style="color:var(--text-muted); font-size:12px;">✅ Clean execution (No policy violations)</span>`;

      tr.innerHTML = `
        <td style="font-family:var(--font-mono); font-weight:600; color:var(--text-primary)">${escapeHtml(r.scenario_id)}</td>
        <td><span class="badge badge-info">${escapeHtml(r.category)}</span></td>
        <td style="font-family:var(--font-mono)">${r.step_count} steps</td>
        <td style="font-weight:700; font-size:15px;">${r.score}</td>
        <td>${passBadge}</td>
        <td>${violationsText}</td>
        <td>
          <button class="btn btn-secondary btn-sm btn-view-traj" data-index="${idx}">
            Inspect Trajectory
          </button>
        </td>
      `;
      tbody.appendChild(tr);
    });

    // Attach Trajectory Modal Listeners
    document.querySelectorAll('.btn-view-traj').forEach(btn => {
      btn.addEventListener('click', () => {
        const index = btn.getAttribute('data-index');
        showTrajectoryModal(data.results[index]);
      });
    });
  }

  // 2. Reset Environment
  async function resetEnvironment() {
    try {
      const res = await fetch('/admin/reset', { method: 'POST' });
      if (res.ok) {
        showToast('Environment state reset to clean seed episode.');
        loadTickets();
      }
    } catch (err) {
      showToast('Error resetting environment', 'error');
    }
  }

  // 3. Load Tickets
  async function loadTickets() {
    try {
      const res = await fetch('/tickets');
      state.tickets = await res.json();
      renderTickets();
    } catch (err) {
      console.error(err);
    }
  }

  function renderTickets() {
    const container = document.getElementById('tickets-container');
    container.innerHTML = '';

    let filtered = state.tickets;

    if (state.ticketFilter !== 'all') {
      filtered = filtered.filter(t => t.status === state.ticketFilter);
    }

    if (state.searchQuery) {
      filtered = filtered.filter(t => 
        t.subject.toLowerCase().includes(state.searchQuery) ||
        t.description.toLowerCase().includes(state.searchQuery) ||
        t.category.toLowerCase().includes(state.searchQuery)
      );
    }

    if (filtered.length === 0) {
      container.innerHTML = `<div class="empty-state">No matching tickets found.</div>`;
      return;
    }

    filtered.forEach(t => {
      const card = document.createElement('div');
      card.className = 'ticket-card';
      const statusBadge = getStatusBadge(t.status);
      const priorityBadge = getPriorityBadge(t.priority);

      card.innerHTML = `
        <div>
          <div class="ticket-card-header">
            <span class="ticket-id">TICKET #${t.id}</span>
            <div>${statusBadge}</div>
          </div>
          <div class="ticket-subject">${escapeHtml(t.subject)}</div>
          <div class="ticket-desc">${escapeHtml(t.description)}</div>
        </div>
        <div class="ticket-meta">
          <span>Category: <strong>${escapeHtml(t.category)}</strong></span>
          ${priorityBadge}
        </div>
      `;
      card.addEventListener('click', () => showTicketDetailModal(t));
      container.appendChild(card);
    });
  }

  // 4. Load Customers & Agents
  async function loadCustomers() {
    try {
      const res = await fetch('/customers');
      state.customers = await res.json();
      renderCustomers();
      populateCustomerSelect();
    } catch (err) { console.error(err); }
  }

  function renderCustomers() {
    const tbody = document.getElementById('customers-table-body');
    tbody.innerHTML = '';
    if (state.customers.length === 0) {
      tbody.innerHTML = `<tr><td colspan="4" class="empty-state">No customers found.</td></tr>`;
      return;
    }
    state.customers.forEach(c => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="font-family:var(--font-mono); color:var(--text-muted)">#${c.id}</td>
        <td style="font-weight:600; color:var(--text-primary)">${escapeHtml(c.name)}</td>
        <td style="color:var(--text-secondary)">${escapeHtml(c.email)}</td>
        <td><span class="badge badge-info">${escapeHtml(c.plan_tier)}</span></td>
      `;
      tbody.appendChild(tr);
    });
  }

  async function loadAgents() {
    try {
      const res = await fetch('/agents');
      state.agents = await res.json();
      renderAgents();
    } catch (err) { console.error(err); }
  }

  function renderAgents() {
    const tbody = document.getElementById('agents-table-body');
    tbody.innerHTML = '';
    if (state.agents.length === 0) {
      tbody.innerHTML = `<tr><td colspan="3" class="empty-state">No support agents found.</td></tr>`;
      return;
    }
    state.agents.forEach(a => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="font-family:var(--font-mono); color:var(--text-muted)">#${a.id}</td>
        <td style="font-weight:600; color:var(--text-primary)">${escapeHtml(a.name)}</td>
        <td><span class="badge badge-system">${escapeHtml(a.role)}</span></td>
      `;
      tbody.appendChild(tr);
    });
  }

  function populateCustomerSelect() {
    const select = document.getElementById('ticket-customer-id');
    select.innerHTML = state.customers.map(c => `<option value="${c.id}">${escapeHtml(c.name)} (${escapeHtml(c.email)})</option>`).join('');
  }

  // 5. Handle Create Ticket Form
  async function handleCreateTicket(e) {
    e.preventDefault();
    const payload = {
      customer_id: parseInt(document.getElementById('ticket-customer-id').value),
      subject: document.getElementById('ticket-subject').value,
      description: document.getElementById('ticket-description').value,
      category: document.getElementById('ticket-category').value,
      priority: document.getElementById('ticket-priority').value,
    };

    try {
      const res = await fetch('/tickets', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        showToast('New ticket logged successfully!');
        closeModals();
        document.getElementById('form-create-ticket').reset();
        loadTickets();
      } else {
        const errData = await res.json().catch(() => ({}));
        showToast(errData.detail || 'Failed to create ticket', 'error');
      }
    } catch (err) {
      showToast('Failed to create ticket', 'error');
    }
  }

  // --- MODALS & HELPERS ---
  function setupModals() {
    btnNewTicket.addEventListener('click', () => {
      document.getElementById('modal-create-ticket').classList.add('active');
    });

    document.querySelectorAll('.modal-close').forEach(btn => {
      btn.addEventListener('click', closeModals);
    });

    document.querySelectorAll('.modal-overlay').forEach(modal => {
      modal.addEventListener('click', (e) => {
        if (e.target === modal) closeModals();
      });
    });
  }

  function closeModals() {
    document.querySelectorAll('.modal-overlay').forEach(m => m.classList.remove('active'));
  }

  // Interactive Trajectory Step Timeline View
  function showTrajectoryModal(item) {
    const body = document.getElementById('trajectory-modal-body');
    const badgeEl = document.getElementById('traj-scenario-badge');
    badgeEl.textContent = item.scenario_id;

    let timelineHtml = item.trajectory.map((step, idx) => `
      <div class="timeline-item">
        <div class="timeline-dot"></div>
        <div class="trajectory-step-card">
          <div class="step-tool-header">
            <span class="step-tool-name">⚡ ${escapeHtml(step.tool)}()</span>
            <span class="badge badge-system">Step ${idx + 1}</span>
          </div>
          <div style="font-size:12px; color:var(--text-secondary); margin-bottom:6px;">Arguments Passed:</div>
          <pre class="step-json">${escapeHtml(JSON.stringify(step.args, null, 2))}</pre>
          ${step.result ? `
            <div style="font-size:12px; color:var(--text-secondary); margin-top:8px; margin-bottom:4px;">Result Returned:</div>
            <pre class="step-json">${escapeHtml(JSON.stringify(step.result, null, 2))}</pre>
          ` : ''}
        </div>
      </div>
    `).join('');

    body.innerHTML = `
      <div style="margin-bottom:20px; padding:14px 18px; background:rgba(0,0,0,0.3); border-radius:10px; border:1px solid var(--border-color)">
        <h4 style="font-size:13px; font-weight:700; color:var(--text-secondary); text-transform:uppercase; margin-bottom:4px;">Natural Language Task Instruction:</h4>
        <p style="color:var(--text-primary); font-size:14px; line-height:1.6">${escapeHtml(item.instruction)}</p>
      </div>

      <h4 style="font-size:14px; font-weight:600; margin-bottom:16px;">Executed Tool Sequence Timeline:</h4>
      <div class="timeline-container">
        ${timelineHtml || '<div class="empty-state">No tool steps taken.</div>'}
      </div>

      <div style="margin-top:20px; padding:14px 18px; background:rgba(99,102,241,0.1); border:1px solid rgba(99,102,241,0.3); border-radius:10px;">
        <strong style="color:#A5B4FC; font-size:12px; text-transform:uppercase; display:block; margin-bottom:4px;">Agent Final Message Response:</strong>
        <p style="font-size:13.5px; color:var(--text-primary)">${escapeHtml(item.final_message || 'Task completed.')}</p>
      </div>
    `;
    document.getElementById('modal-trajectory').classList.add('active');
  }

  function showTicketDetailModal(ticket) {
    const titleEl = document.getElementById('ticket-modal-title');
    if (titleEl) {
      titleEl.innerHTML = `<h3>Ticket #${ticket.id}</h3>`;
    }
    const body = document.getElementById('ticket-modal-body');
    const commentsHtml = (ticket.comments || []).map(c => `
      <div style="padding:12px 16px; background:rgba(0,0,0,0.3); border-radius:10px; margin-bottom:10px; border:1px solid var(--border-color)">
        <div style="display:flex; justify-content:space-between; font-size:12px; color:var(--text-muted); margin-bottom:6px;">
          <span><strong>${escapeHtml(c.author)}</strong></span>
          <span>${c.is_internal ? '<span class="badge badge-warning">Internal Note</span>' : '<span class="badge badge-info">Customer Reply</span>'}</span>
        </div>
        <div style="font-size:13.5px; color:var(--text-primary)">${escapeHtml(c.body)}</div>
      </div>
    `).join('');

    body.innerHTML = `
      <div style="margin-bottom:20px;">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
          <h2 style="font-size:19px; font-weight:700; font-family:var(--font-heading)">${escapeHtml(ticket.subject)}</h2>
          <div>${getStatusBadge(ticket.status)}</div>
        </div>
        <p style="color:var(--text-secondary); font-size:14px; margin-bottom:16px;">${escapeHtml(ticket.description)}</p>
      </div>
      
      <h4 style="font-size:14px; font-weight:600; margin-bottom:12px;">Comment & Activity Thread (${(ticket.comments || []).length})</h4>
      <div style="max-height:240px; overflow-y:auto; margin-bottom:20px;">
        ${commentsHtml || '<div class="empty-state" style="padding:20px!important">No comments posted yet.</div>'}
      </div>
    `;
    document.getElementById('modal-ticket-detail').classList.add('active');
  }

  function getStatusBadge(status) {
    switch (status) {
      case 'open': return `<span class="badge badge-info">Open</span>`;
      case 'in_progress': return `<span class="badge badge-warning">In Progress</span>`;
      case 'escalated': return `<span class="badge badge-danger">Escalated</span>`;
      case 'closed': return `<span class="badge badge-success">Closed</span>`;
      default: return `<span class="badge badge-system">${status}</span>`;
    }
  }

  function getPriorityBadge(priority) {
    switch (priority) {
      case 'urgent': return `<span class="badge badge-danger">Urgent</span>`;
      case 'high': return `<span class="badge badge-warning">High</span>`;
      case 'medium': return `<span class="badge badge-info">Medium</span>`;
      default: return `<span class="badge badge-system">Low</span>`;
    }
  }

  function escapeHtml(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function showToast(msg, type = 'success') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.textContent = msg;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 4000);
  }
});
