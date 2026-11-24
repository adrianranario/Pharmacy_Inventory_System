(function () {
    function initPos() {
    const onDocument = window.pmsOnDocument || function (type, handler, options) {
        document.addEventListener(type, handler, options);
    };
    const csrf = document.getElementById('pos-csrf').value;
    const messageBox = document.getElementById('pos-message');
    const searchForm = document.getElementById('pos-search-form');
    const searchInput = document.getElementById('pos-search');
    const searchField = document.getElementById('scanner-field');
    const results = document.getElementById('pos-results');
    const cartCard = document.getElementById('pos-cart-card');

    const discountInput = document.getElementById('pos-discount');
    const paymentSelect = document.getElementById('pos-payment');
    const paidInput = document.getElementById('pos-paid');
    const checkoutButton = document.getElementById('pos-checkout');
    const subtotalDisplay = document.getElementById('summary-subtotal');
    const discountAmountDisplay = document.getElementById('summary-discount');
    const totalDisplay = document.getElementById('summary-total');
    const changeDisplay = document.getElementById('pos-change');

    const successModal = document.getElementById('success-modal');
    const successDetail = document.getElementById('success-detail');
    const successReceipt = document.getElementById('success-receipt');
    const successNew = document.getElementById('success-new');
    const shortcutsModal = document.getElementById('shortcuts-modal');
    const shortcutsButton = document.getElementById('pos-shortcuts-btn');
    const fullscreenButton = document.getElementById('pos-fullscreen-btn');

    let messageTimer = null;
    let activeResultIndex = -1;
    let currentSubtotal = parseFloat(document.getElementById('pos-initial-subtotal').value) || 0;
    let currentCount = parseInt((document.getElementById('cart-count') || {}).textContent, 10) || 0;
    let paidTouched = false;

    function money(value) {
        const amount = Number(value) || 0;
        return '₱' + amount.toLocaleString('en-PH', {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        });
    }

    function showMessage(text, isError, isInfo) {
        messageBox.textContent = text;
        messageBox.classList.toggle('pos-message-error', Boolean(isError));
        messageBox.classList.toggle('pos-message-info', Boolean(isInfo));
        messageBox.hidden = false;
        if (messageTimer) clearTimeout(messageTimer);
        messageTimer = setTimeout(function () {
            messageBox.hidden = true;
        }, isError ? 5000 : 3000);
    }

    function escapeHtml(value) {
        return String(value == null ? '' : value)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    function focusScanner() {
        searchInput.focus();
        searchInput.select();
    }

    function focusCheckoutField(field) {
        if (!shortcutsModal.hidden || !successModal.hidden) return;
        field.focus();
        if (typeof field.select === 'function') field.select();
        field.scrollIntoView({block: 'nearest'});
    }

    function setFullscreen(enabled) {
        document.body.classList.toggle('pos-fullscreen', enabled);
        fullscreenButton.setAttribute('aria-pressed', String(enabled));
        fullscreenButton.title = enabled ? 'Exit full screen (Ctrl+F11)' : 'Full screen (Ctrl+F11)';
    }

    function toggleFullscreen() {
        setFullscreen(!document.body.classList.contains('pos-fullscreen'));
        focusScanner();
    }

    function openShortcuts() {
        shortcutsModal.hidden = false;
    }

    function closeShortcuts() {
        shortcutsModal.hidden = true;
        focusScanner();
    }

    function highlightResult(index) {
        const rows = results.querySelectorAll('.pos-result');
        if (!rows.length) return;
        activeResultIndex = (index + rows.length) % rows.length;
        rows.forEach(function (row, rowIndex) {
            row.classList.toggle('is-active', rowIndex === activeResultIndex);
        });
        rows[activeResultIndex].scrollIntoView({block: 'nearest'});
    }

    function adjustResultQuantity(delta) {
        if (results.hidden || !results.querySelector('.pos-result')) return;
        if (activeResultIndex < 0) {
            showMessage('Press ↓ to highlight a medicine first.', false, true);
            return;
        }
        const row = results.querySelector('[data-result-index="' + activeResultIndex + '"]');
        const input = row && row.querySelector('.pos-add-qty');
        if (!input) return;
        const max = parseInt(input.max, 10) || 9999;
        const current = parseInt(input.value, 10) || 1;
        const next = Math.min(Math.max(current + delta, 1), max);
        if (next === current) return;
        input.value = next;
    }

    function canAdjustQuantity(target) {
        if (!isTypingTarget(target)) return true;
        return target === searchInput && activeResultIndex >= 0;
    }

    function canDeleteCartItem(target) {
        if (target && target.classList && target.classList.contains('pos-qty')) return true;
        return !isTypingTarget(target);
    }

    async function postData(url, data) {
        const body = new URLSearchParams();
        Object.keys(data).forEach(function (key) {
            body.append(key, data[key]);
        });
        const response = await fetch(url, {
            method: 'POST',
            headers: {
                'X-CSRFToken': csrf,
                'X-Requested-With': 'XMLHttpRequest',
            },
            body: body,
        });
        try {
            return await response.json();
        } catch (error) {
            return {ok: false, error: 'Your session may have expired. Please sign in again.'};
        }
    }

    function calculateDiscount() {
        let percent = parseFloat(discountInput.value) || 0;
        if (percent < 0) percent = 0;
        if (percent > 100) percent = 100;
        return Math.round((currentSubtotal * percent / 100) * 100) / 100;
    }

    function updateSummary() {
        const discount = calculateDiscount();
        const total = Math.max(currentSubtotal - discount, 0);

        subtotalDisplay.textContent = money(currentSubtotal);
        discountAmountDisplay.textContent = money(discount);
        totalDisplay.textContent = money(total);

        if (!paidTouched) {
            paidInput.value = total.toFixed(2);
        }

        const paid = parseFloat(paidInput.value) || 0;
        const change = paid - total;
        changeDisplay.textContent = money(change);
        changeDisplay.classList.toggle('negative', change < 0);

        checkoutButton.disabled = currentCount === 0;
    }

    function markSelectedCartRow(input) {
        cartCard.querySelectorAll('.pos-cart-table tbody tr').forEach(function (row) {
            row.classList.toggle('is-selected', Boolean(input) && row.contains(input));
        });
    }

    function selectCartItem() {
        const inputs = cartCard.querySelectorAll('.pos-qty');
        if (!inputs.length) {
            showMessage('Cart is empty.', false, true);
            return;
        }
        const input = inputs[inputs.length - 1];
        markSelectedCartRow(input);
        input.focus();
        input.select();
        input.scrollIntoView({block: 'nearest'});
    }

    async function removeCartItem(stockId) {
        const payload = await postData('/pos/update/', {
            stock_id: stockId,
            quantity: 0,
        });
        handlePayload(payload);
        focusScanner();
    }

    function renderCart(payload) {
        const focused = document.activeElement;
        const activeStockId = focused && focused.classList.contains('pos-qty')
            ? focused.dataset.stockId
            : null;
        cartCard.innerHTML = payload.html;
        currentSubtotal = parseFloat(payload.subtotal) || 0;
        currentCount = Number(payload.count) || 0;
        updateSummary();
        if (activeStockId) {
            const target = Array.from(cartCard.querySelectorAll('.pos-qty')).find(function (input) {
                return input.dataset.stockId === activeStockId;
            });
            if (target) {
                markSelectedCartRow(target);
                target.focus();
                target.select();
            }
        }
    }

    function handlePayload(payload) {
        if (!payload.ok) {
            showMessage(payload.error || 'Something went wrong.', true);
            return false;
        }
        if (payload.notice) {
            showMessage(payload.notice, false, true);
        }
        renderCart(payload);
        return true;
    }

    function hideResults() {
        results.hidden = true;
        results.innerHTML = '';
        activeResultIndex = -1;
    }

    function renderResults(medicines) {
        activeResultIndex = -1;
        if (!medicines.length) {
            results.innerHTML = '<p class="pos-no-results">No medicines found.</p>';
            results.hidden = false;
            return;
        }

        let html = '';
        medicines.forEach(function (medicine, index) {
            const hasStock = medicine.batches.length > 0;
            const firstBatch = medicine.batches[0];
            const options = hasStock
                ? medicine.batches.map(function (batch) {
                    return '<option value="' + batch.id + '" data-remaining="' + batch.remaining + '">'
                        + escapeHtml(batch.batch) + ' · exp ' + escapeHtml(batch.expiry)
                        + ' · ' + batch.remaining + ' left</option>';
                }).join('')
                : '<option value="">Out of stock</option>';

            const detail = [medicine.generic_name, medicine.strength]
                .filter(Boolean).map(escapeHtml).join(' · ');
            const barcode = medicine.barcode
                ? ' · ' + escapeHtml(medicine.barcode)
                : '';
            const inCart = medicine.in_cart
                ? '<span class="pos-in-cart">In cart</span>'
                : '';

            html += '<div class="pos-result" data-result-index="' + index + '">'
                + '<div class="pos-result-info">'
                + '<div class="pos-result-title"><strong>' + escapeHtml(medicine.brand_name) + '</strong>' + inCart + '</div>'
                + '<small class="muted">' + detail + barcode + '</small>'
                + '</div>'
                + '<div class="pos-result-controls">'
                + '<select class="pos-batch" aria-label="Batch for ' + escapeHtml(medicine.brand_name) + '">' + options + '</select>'
                + '<input class="pos-add-qty" type="number" min="1" max="' + (firstBatch ? firstBatch.remaining : 1) + '" value="1" aria-label="Quantity for ' + escapeHtml(medicine.brand_name) + '">'
                + '<span class="pos-result-price">' + money(medicine.price) + '</span>'
                + '<button type="button" class="button pos-add" data-medicine-id="' + medicine.id + '"' + (hasStock ? '' : ' disabled') + '>Add</button>'
                + '</div>'
                + '</div>';
        });
        results.innerHTML = html;
        results.hidden = false;
    }

    async function doSearch(query) {
        const response = await fetch('/pos/search/?q=' + encodeURIComponent(query));
        let data;
        try {
            data = await response.json();
        } catch (error) {
            showMessage('Unable to search medicines. Please try again.', true);
            return;
        }
        if (data.exact_barcode && data.medicines.length === 1) {
            await addMedicine({medicine_id: data.medicines[0].id});
            return;
        }
        renderResults(data.medicines);
    }

    function submitSearch() {
        const query = searchInput.value.trim();
        if (!query) {
            hideResults();
            return;
        }
        doSearch(query);
    }

    async function addMedicine(values) {
        const payload = await postData('/pos/add/', values);
        if (handlePayload(payload)) {
            searchInput.value = '';
            hideResults();
            focusScanner();
        }
    }

    async function addBarcode(code) {
        const payload = await postData('/pos/add/', {barcode: code, quantity: 1});
        if (payload.ok) {
            handlePayload(payload);
            searchInput.value = '';
            hideResults();
            return;
        }
        showMessage(payload.error || 'Barcode not found.', true);
        if ((payload.error || '').startsWith('Unregistered')) {
            searchInput.value = code;
            await doSearch(code);
        }
    }

    searchForm.addEventListener('submit', function (event) {
        event.preventDefault();
        submitSearch();
    });

    // Detect fast keyboard input from USB barcode scanners and submit after a short pause.
    let lastKeyTime = 0;
    let rapidInput = false;
    let scanTimer = null;

    if (window.pmsAddCleanup) {
        window.pmsAddCleanup(function () {
            if (messageTimer) clearTimeout(messageTimer);
            if (scanTimer) clearTimeout(scanTimer);
        });
    }
    searchInput.addEventListener('keydown', function (event) {
        const now = performance.now();
        if (event.key.length === 1 && lastKeyTime && now - lastKeyTime < 55) {
            rapidInput = true;
        }
        lastKeyTime = now;
        if (event.ctrlKey || event.metaKey) return;

        const hasResults = !results.hidden && results.querySelector('.pos-result');
        if (hasResults && event.key === 'ArrowDown') {
            event.preventDefault();
            highlightResult(activeResultIndex + 1);
            return;
        }
        if (hasResults && event.key === 'ArrowUp') {
            event.preventDefault();
            highlightResult(activeResultIndex - 1);
            return;
        }
        if (event.key === 'Enter' && activeResultIndex >= 0) {
            event.preventDefault();
            rapidInput = false;
            const addButton = results.querySelector('[data-result-index="' + activeResultIndex + '"] .pos-add');
            if (addButton) addButton.click();
            return;
        }
        if (event.key === 'Enter') {
            event.preventDefault();
            rapidInput = false;
            submitSearch();
        }
    });
    searchInput.addEventListener('input', function () {
        if (scanTimer) clearTimeout(scanTimer);
        if (rapidInput && searchInput.value.trim().length >= 4) {
            scanTimer = setTimeout(function () {
                rapidInput = false;
                submitSearch();
            }, 140);
        }
    });

    onDocument('click', function (event) {
        if (!searchField.contains(event.target)) {
            hideResults();
        }
    });

    onDocument('click', async function (event) {
        const addButton = event.target.closest('.pos-add');
        if (addButton) {
            const result = addButton.closest('.pos-result');
            const select = result.querySelector('.pos-batch');
            const quantityInput = result.querySelector('.pos-add-qty');
            const values = {
                medicine_id: addButton.dataset.medicineId,
                quantity: quantityInput ? quantityInput.value : 1,
            };
            if (select && select.value) values.stock_id = select.value;
            await addMedicine(values);
            return;
        }

        const removeButton = event.target.closest('.pos-remove');
        if (removeButton) {
            await removeCartItem(removeButton.dataset.stockId);
        }
    });

    onDocument('change', async function (event) {
        if (event.target.classList.contains('pos-batch')) {
            const option = event.target.options[event.target.selectedIndex];
            const qty = event.target.closest('.pos-result').querySelector('.pos-add-qty');
            if (qty && option) qty.max = option.dataset.remaining || 1;
            return;
        }

        if (event.target.classList.contains('pos-qty')) {
            const max = parseInt(event.target.max, 10) || 0;
            let quantity = parseInt(event.target.value, 10) || 0;
            if (quantity < 1) quantity = 1;
            if (max && quantity > max) {
                quantity = max;
                showMessage('Only ' + max + ' available for this batch.', true);
            }
            event.target.value = quantity;
            const payload = await postData('/pos/update/', {
                stock_id: event.target.dataset.stockId,
                quantity: quantity,
            });
            handlePayload(payload);
        }
    });

    paidInput.addEventListener('input', function () {
        paidTouched = true;
        updateSummary();
    });
    discountInput.addEventListener('input', updateSummary);

    checkoutButton.addEventListener('click', async function () {
        if (currentCount === 0) {
            showMessage('Cart is empty.', true);
            return;
        }
        const discount = calculateDiscount();
        const total = Math.max(currentSubtotal - discount, 0);
        const paid = parseFloat(paidInput.value) || 0;
        if (paid + 0.005 < total) {
            showMessage('Insufficient payment. Change cannot be negative.', true);
            return;
        }
        checkoutButton.disabled = true;
        const payload = await postData('/pos/checkout/', {
            discount_percent: discountInput.value,
            payment_method: paymentSelect.value,
            amount_paid: paidInput.value,
        });
        checkoutButton.disabled = currentCount === 0;

        if (!payload.ok) {
            showMessage(payload.error || 'Unable to complete transaction.', true);
            return;
        }

        const cleared = await postData('/pos/clear/', {});
        renderCart(cleared);
        discountInput.value = '0';
        paidTouched = false;
        paymentSelect.value = 'cash';
        updateSummary();

        successDetail.textContent = 'Receipt ' + payload.invoice + ' has been generated.';
        successReceipt.href = payload.receipt_url;
        successModal.hidden = false;
    });

    function closeSuccessModal() {
        successModal.hidden = true;
        focusScanner();
    }
    successNew.addEventListener('click', closeSuccessModal);
    successModal.querySelectorAll('[data-close-success]').forEach(function (element) {
        element.addEventListener('click', closeSuccessModal);
    });
    fullscreenButton.addEventListener('click', toggleFullscreen);
    shortcutsButton.addEventListener('click', openShortcuts);
    shortcutsModal.querySelectorAll('[data-close-shortcuts]').forEach(function (element) {
        element.addEventListener('click', closeShortcuts);
    });

    function isTypingTarget(target) {
        if (!target) return false;
        const tag = target.tagName;
        return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target.isContentEditable;
    }

    onDocument('keydown', function (event) {
        if (event.key === 'F1') {
            event.preventDefault();
            if (shortcutsModal.hidden && successModal.hidden) {
                focusScanner();
            }
            return;
        }
        if (event.key === 'Delete' && canDeleteCartItem(event.target)) {
            event.preventDefault();
            if (successModal.hidden && shortcutsModal.hidden) {
                const row = cartCard.querySelector('.pos-cart-table tbody tr.is-selected');
                const button = row && row.querySelector('.pos-remove');
                if (!button) {
                    showMessage('Press F3 to select a cart item first.', false, true);
                    return;
                }
                removeCartItem(button.dataset.stockId);
            }
            return;
        }
        if (event.key === 'F3') {
            event.preventDefault();
            selectCartItem();
            return;
        }
        if (event.key === 'F5') {
            event.preventDefault();
            focusCheckoutField(discountInput);
            return;
        }
        if (event.key === 'F6') {
            event.preventDefault();
            focusCheckoutField(paymentSelect);
            return;
        }
        if (event.key === 'F7') {
            event.preventDefault();
            focusCheckoutField(paidInput);
            return;
        }
        if (event.key === 'F8') {
            event.preventDefault();
            if (!successModal.hidden) {
                successReceipt.click();
            }
            return;
        }
        if (event.key === 'F9') {
            event.preventDefault();
            if (!successModal.hidden) {
                successNew.click();
            }
            return;
        }
        // F2 and F4 have no POS action; swallow them in full screen so the
        // browser does not react to them.
        if ((event.key === 'F2' || event.key === 'F4') &&
                document.body.classList.contains('pos-fullscreen')) {
            event.preventDefault();
            return;
        }
        if (event.ctrlKey && event.key === 'F11') {
            event.preventDefault();
            toggleFullscreen();
            return;
        }
        if (event.ctrlKey && event.key === 'Enter') {
            event.preventDefault();
            if (successModal.hidden && shortcutsModal.hidden) {
                checkoutButton.click();
            }
            return;
        }
        if (event.key === 'Escape') {
            if (!shortcutsModal.hidden) {
                event.preventDefault();
                closeShortcuts();
            } else if (!successModal.hidden) {
                event.preventDefault();
                closeSuccessModal();
            } else if (!results.hidden) {
                hideResults();
            }
            return;
        }
        if ((event.key === '+' || event.key === '=') && canAdjustQuantity(event.target)) {
            event.preventDefault();
            adjustResultQuantity(1);
            return;
        }
        if ((event.key === '-' || event.key === '_') && canAdjustQuantity(event.target)) {
            event.preventDefault();
            adjustResultQuantity(-1);
            return;
        }
        if (event.key === '?' && !isTypingTarget(event.target)) {
            event.preventDefault();
            openShortcuts();
        }
    });

    const startFullscreen = new URLSearchParams(window.location.search).get('fullscreen') === '1';
    setFullscreen(startFullscreen);
    if (startFullscreen) {
        const cleanUrl = new URL(window.location.href);
        cleanUrl.searchParams.delete('fullscreen');
        if (window.Turbo && Turbo.navigator && Turbo.navigator.history) {
            Turbo.navigator.history.replace(cleanUrl);
        } else {
            window.history.replaceState(window.history.state, document.title, cleanUrl.href);
        }
    }
    updateSummary();
    focusScanner();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initPos, { once: true });
    } else {
        initPos();
    }
})();
