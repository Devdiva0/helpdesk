document.addEventListener('DOMContentLoaded', () => {
  // Global State
  let state = {
    currentTab: 'eval',
    evalResults: null,
    tickets: [],
    customers: [],
    agents: [],
    ticketFilter: 'all'
  };

  // DOM Elements
  const navItems = document.querySelectorAll('.nav-item');
  const tabPanes = document.querySelectorAll('.tab-pane');
  const pageTitle = document.getElementById('page-title');
  const pageSubtitle = document.getElementById('page-subtitle');
  const btnNewTicket = document.getElementById('btn-new-ticket');
  const btnResetEnv = document.getElementById('btn-reset-env');
  const btnRunEval = document.getElementById('btn-run-eval');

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
      pageTitle.textContent = 'Evaluation Benchmark';
      pageSubtitle.textContent = 'Simulated B2B workflow evaluation & RL agent trajectory scoring engine';
      btnNewTicket.style.display = 'none';
    } else if (tab === 'tickets') {
      pageTitle.textContent = 'Support Tickets Board';
      pageSubtitle.textContent = 'Manage active tickets, SLA timers, and agent assignments';
      btnNewTicket.style.display = 'inline-flex';
      loadTickets();
    } else if (tab === 'customers') {
      pageTitle.textContent = 'Customers & Support Agents';
      pageSubtitle.textContent = 'Enterprise customer profiles and agent tier routing table';
      btnNewTicket.style.display = 'none';
      loadCustomers();
      loadAgents();
    }
  }

  // --- EVENT LISTENERS ---
  function setupEventListeners() {
    btnRunEval.addEventListener('click', runEvaluationBenchmark);
    btnResetEnv.addEventListener('click', resetEnvironment);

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

  // 1. Run Evaluation Benchmark
  async function runEvaluationBenchmark() {
    btnRunEval.disabled = true;
    btnRunEval.innerHTML = `<span class="pulse-dot"></span> Evaluating...`;
    showToast('Running scenario evaluation benchmark...');

    try {
      const res = await fetch('/admin/eval', { method: 'POST' });
      const data = await res.json();
      state.evalResults = data;
      renderEvalReport(data);
      showToast('Benchmark completed successfully!');
    } catch (err) {
      console.error(err);
      showToast('Error running evaluation benchmark', 'error');
    } finally {
      btnRunEval.disabled = false;
      btnRunEval.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5 3 19 12 5 21 5 3"/></svg><span>Run Benchmark</span>`;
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
        ? `<span style="color:#FCA5A5; font-size:12px;">⚠️ ${r.violations.join('; ')}</span>`
        : `<span style="color:var(--text-muted)">—</span>`;

      tr.innerHTML = `
        <td style="font-family:var(--font-mono); font-weight:600">${r.scenario_id}</td>
        <td><span class="badge badge-info">${r.category}</span></td>
        <td style="font-family:var(--font-mono)">${r.step_count}</td>
        <td style="font-weight:700">${r.score}</td>
        <td>${passBadge}</td>
        <td>${violationsText}</td>
        <td>
          <button class="btn btn-secondary btn-sm btn-view-traj" data-index="${idx}">
            View Trajectory
          </button>
        </td>
      `;
      tbody.appendChild(tr);
    });

    // Attach Trajectory Modal Listeners
    document.querySelectorAll('.btn-view-traj').forEach(btn => {
      btn.addEventListener('click', (e) => {
        const index = e.target.getAttribute('data-index');
        showTrajectoryModal(data.results[index]);
      });
    });
  }

  // 2. Reset Environment
  async function resetEnvironment() {
    try {
      const res = await fetch('/admin/reset', { method: 'POST' });
      if (res.ok) {
        showToast('Environment reset to initial seed state.');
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
      filtered = state.tickets.filter(t => t.status === state.ticketFilter);
    }

    if (filtered.length === 0) {
      container.innerHTML = `<div class="empty-state">No ${state.ticketFilter} tickets found.</div>`;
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
          <div class="ticket-subject">${t.subject}</div>
          <div class="ticket-desc">${t.description}</div>
        </div>
        <div class="ticket-meta">
          <span>Category: <strong>${t.category}</strong></span>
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
    state.customers.forEach(c => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="font-weight:600">${c.name}</td>
        <td style="color:var(--text-secondary)">${c.email}</td>
        <td><span class="badge badge-info">${c.tier}</span></td>
        <td style="font-family:var(--font-mono)">$${c.lifetime_value.toLocaleString()}</td>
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
    state.agents.forEach(a => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="font-weight:600">${a.name}</td>
        <td style="color:var(--text-secondary)">${a.email}</td>
        <td><span class="badge badge-system">${a.role}</span></td>
      `;
      tbody.appendChild(tr);
    });
  }

  function populateCustomerSelect() {
    const select = document.getElementById('ticket-customer-id');
    select.innerHTML = state.customers.map(c => `<option value="${c.id}">${c.name} (${c.email})</option>`).join('');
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
        showToast('Ticket created successfully!');
        closeModals();
        document.getElementById('form-create-ticket').reset();
        loadTickets();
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

  function showTrajectoryModal(item) {
    const body = document.getElementById('trajectory-modal-body');
    let stepsHtml = item.trajectory.map((step, idx) => `
      <div class="trajectory-step">
        <div style="display:flex; justify-content:space-between; margin-bottom:4px;">
          <span class="step-num">STEP ${idx + 1}</span>
          <span class="step-tool">${step.tool}()</span>
        </div>
        <div class="step-args">Args: ${JSON.stringify(step.args, null, 2)}</div>
      </div>
    `).join('');

    body.innerHTML = `
      <div style="margin-bottom:16px;">
        <h4 style="font-size:15px; font-weight:600; margin-bottom:4px;">Instruction:</h4>
        <p style="color:var(--text-secondary); font-size:13px;">${item.instruction}</p>
      </div>
      <h4 style="font-size:15px; font-weight:600; margin-bottom:12px;">Tool Execution Sequence:</h4>
      ${stepsHtml || '<div class="empty-state">No tool steps taken.</div>'}
      <div style="margin-top:16px; padding:12px; background:rgba(0,0,0,0.4); border-radius:6px;">
        <strong>Final Response:</strong> ${item.final_message || 'Task completed.'}
      </div>
    `;
    document.getElementById('modal-trajectory').classList.add('active');
  }

  function showTicketDetailModal(ticket) {
    const body = document.getElementById('ticket-modal-body');
    const commentsHtml = (ticket.comments || []).map(c => `
      <div style="padding:10px 14px; background:rgba(0,0,0,0.3); border-radius:8px; margin-bottom:8px;">
        <div style="display:flex; justify-content:space-between; font-size:12px; color:var(--text-muted); margin-bottom:4px;">
          <span><strong>${c.author}</strong> ${c.is_internal ? '<span class="badge badge-warning">Internal Note</span>' : ''}</span>
        </div>
        <div style="font-size:13px;">${c.body}</div>
      </div>
    `).join('');

    body.innerHTML = `
      <div style="margin-bottom:20px;">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
          <h2 style="font-size:18px; font-weight:700">${ticket.subject}</h2>
          <div>${getStatusBadge(ticket.status)}</div>
        </div>
        <p style="color:var(--text-secondary); font-size:14px; margin-bottom:16px;">${ticket.description}</p>
      </div>
      
      <h4 style="font-size:14px; font-weight:600; margin-bottom:12px;">Activity / Comments (${(ticket.comments || []).length})</h4>
      <div style="max-height:200px; overflow-y:auto; margin-bottom:20px;">
        ${commentsHtml || '<div class="empty-state" style="padding:20px!important">No comments yet.</div>'}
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

  function showToast(msg, type = 'success') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = 'toast';
    toast.textContent = msg;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 4000);
  }
});
