(function () {
    // Turbo Drive handles link navigation; keep Django forms as normal posts so
    // validation errors and redirects keep their existing behaviour.
    if (window.Turbo) {
        Turbo.config.forms.mode = 'off';
    }

    if (window.__pmsShellReady) return;
    window.__pmsShellReady = true;

    let nextActiveHref = null;
    let nextUserInfo = null;

    const navRules = [
        [/^\/$/, '/'],
        [/^\/pos\/?$/, '/pos/'],
        [/^\/pos\/new-sale\/?$/, '/pos/'],
        [/^\/pos\/transactions\/?$/, '/pos/transactions/'],
        [/^\/inventory\/?$/, '/inventory/medicines/'],
        [/^\/inventory\/medicines\/?$/, '/inventory/medicines/'],
        [/^\/inventory\/categories\/?$/, '/inventory/categories/'],
        [/^\/inventory\/suppliers\/?$/, '/inventory/suppliers/'],
        [/^\/inventory\/stocks\/?$/, '/inventory/stocks/'],
        [/^\/accounts\/roles\/?$/, '/accounts/roles/'],
        [/^\/accounts\/audit-logs\/?$/, '/accounts/audit-logs/'],
        [/^\/accounts\/settings\/?$/, '/accounts/settings/'],
    ];

    function activeHrefForPath(path) {
        for (const [pattern, href] of navRules) {
            if (pattern.test(path)) return href;
        }
        return null;
    }

    function syncActiveNav(fallbackHref) {
        const sidebar = document.getElementById('sidebar');
        if (!sidebar) return;

        const href = activeHrefForPath(window.location.pathname) || fallbackHref || null;
        sidebar.querySelectorAll('.nav-item.active').forEach(function (item) {
            item.classList.remove('active');
        });
        if (href) {
            sidebar.querySelectorAll('.nav-item').forEach(function (item) {
                if (item.getAttribute('href') === href) item.classList.add('active');
            });
        }
    }

    const pageCleanups = [];

    // Page scripts use this so their document-level listeners are removed
    // before Turbo swaps in the next body.
    window.pmsOnDocument = function (type, handler, options) {
        document.addEventListener(type, handler, options);
        pageCleanups.push(function () {
            document.removeEventListener(type, handler, options);
        });
    };

    window.pmsAddCleanup = function (callback) {
        pageCleanups.push(callback);
    };

    function closeMobileSidebar() {
        document.body.classList.remove('sidebar-open');
        const toggle = document.getElementById('sidebar-toggle');
        if (toggle) toggle.setAttribute('aria-expanded', 'false');
    }

    // ---------- Topbar notifications ----------

    function notificationParts() {
        return {
            toggle: document.getElementById('notification-toggle'),
            panel: document.getElementById('notification-panel'),
        };
    }

    function filterNotifications(kind) {
        const { panel } = notificationParts();
        if (!panel) return;
        panel.querySelectorAll('.notification-tab').forEach(function (tab) {
            const active = tab.dataset.notificationFilter === kind;
            tab.classList.toggle('active', active);
            tab.setAttribute('aria-selected', String(active));
        });
        let visible = 0;
        panel.querySelectorAll('.notification-list li[data-kind]').forEach(function (item) {
            const show = kind === 'all' || item.dataset.kind === kind;
            item.hidden = !show;
            if (show) visible += 1;
        });
        const empty = panel.querySelector('.notification-empty');
        if (empty) empty.hidden = visible > 0;
    }

    function setNotificationsOpen(open, kind) {
        const { toggle, panel } = notificationParts();
        if (!toggle || !panel) return;
        if (open) filterNotifications(kind || 'all');
        panel.hidden = !open;
        toggle.setAttribute('aria-expanded', String(open));
    }

    window.pmsOpenNotifications = function (kind) {
        setNotificationsOpen(true, kind);
    };

    document.addEventListener('click', function (event) {
        const target = event.target instanceof Element ? event.target : null;
        if (!target) return;

        const opener = target.closest('[data-open-notifications]');
        if (opener) {
            event.preventDefault();
            event.stopPropagation();
            setNotificationsOpen(true, opener.dataset.openNotifications || 'all');
            const { toggle } = notificationParts();
            if (toggle) toggle.scrollIntoView({ block: 'nearest' });
            return;
        }

        if (target.closest('#notification-toggle')) {
            const { panel } = notificationParts();
            setNotificationsOpen(panel ? panel.hidden : false);
            return;
        }

        const tab = target.closest('[data-notification-filter]');
        if (tab) {
            filterNotifications(tab.dataset.notificationFilter);
            return;
        }

        if (!target.closest('#notification-panel')) setNotificationsOpen(false);

        if (target.closest('#sidebar-toggle')) {
            const open = document.body.classList.toggle('sidebar-open');
            target.closest('#sidebar-toggle').setAttribute('aria-expanded', String(open));
            return;
        }

        if (target.closest('#sidebar-overlay')) {
            closeMobileSidebar();
            return;
        }

        if (target.closest('#sidebar-collapse')) {
            // Kept on <html>, which Turbo never replaces, so the collapsed
            // state survives page changes without the sidebar re-animating.
            const collapsed = document.documentElement.classList.toggle('sidebar-collapsed');
            try { localStorage.setItem('pms-sidebar-collapsed', collapsed ? '1' : '0'); } catch (e) {}
        }
    });

    document.addEventListener('keydown', function (event) {
        if (event.key !== 'Escape') return;
        const { toggle, panel } = notificationParts();
        if (panel && !panel.hidden) {
            setNotificationsOpen(false);
            if (toggle) toggle.focus();
            return;
        }
        closeMobileSidebar();
    });

    window.addEventListener('resize', function () {
        if (window.innerWidth > 900) closeMobileSidebar();
    });

    document.addEventListener('turbo:before-render', function (event) {
        while (pageCleanups.length) pageCleanups.pop()();

        const newBody = event.detail && event.detail.newBody;
        nextActiveHref = null;
        nextUserInfo = null;
        if (!newBody) return;

        const active = newBody.querySelector('#sidebar .nav-item.active');
        nextActiveHref = active ? active.getAttribute('href') : null;

        const name = newBody.querySelector('#sidebar .sidebar-user strong');
        const role = newBody.querySelector('#sidebar .sidebar-user small');
        if (name && role) nextUserInfo = [name.textContent.trim(), role.textContent.trim()];
    });

    document.addEventListener('turbo:render', function () {
        syncActiveNav(nextActiveHref);

        const sidebar = document.getElementById('sidebar');
        if (sidebar && nextUserInfo) {
            const name = sidebar.querySelector('.sidebar-user strong');
            const role = sidebar.querySelector('.sidebar-user small');
            if (name) name.textContent = nextUserInfo[0];
            if (role) role.textContent = nextUserInfo[1];
        }
    });

    // ---------- Phone-friendly tables ----------
    // On small screens list tables turn into stacked cards (see style.css).
    // Each cell gets its column heading as data-label so the card can show
    // "Batch: BT-2" instead of a bare value. The POS cart keeps its layout.
    function labelTables(root) {
        (root || document).querySelectorAll('table.data-table:not(.pos-cart-table)').forEach(function (table) {
            const headings = Array.from(table.querySelectorAll('thead th')).map(function (th) {
                return th.textContent.trim();
            });
            table.classList.add('stack-on-phone');
            table.querySelectorAll('tbody tr').forEach(function (row) {
                Array.from(row.children).forEach(function (cell, index) {
                    if (headings[index] && !cell.hasAttribute('data-label')) {
                        cell.setAttribute('data-label', headings[index]);
                    }
                });
            });
        });
    }

    document.addEventListener('turbo:load', function () { labelTables(); });
    labelTables();

    syncActiveNav();
})();
