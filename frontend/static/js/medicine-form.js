(function () {
    if (window.__pmsMedicineFormReady) return;
    window.__pmsMedicineFormReady = true;

    document.addEventListener('click', function (event) {
        const button = event.target instanceof Element
            ? event.target.closest('[data-toggle-new]')
            : null;
        if (!button) return;

        const fieldName = button.getAttribute('data-toggle-new');
        const row = document.getElementById(fieldName + '_row');
        const input = document.getElementById('id_' + fieldName);
        if (!row || !input) return;

        const isOpen = !row.hidden;
        row.hidden = isOpen;

        if (isOpen) {
            input.value = '';
            button.classList.remove('active');
            button.setAttribute('aria-expanded', 'false');
        } else {
            input.focus();
            button.classList.add('active');
            button.setAttribute('aria-expanded', 'true');
        }
    });
})();
