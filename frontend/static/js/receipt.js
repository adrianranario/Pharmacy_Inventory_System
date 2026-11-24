(function () {
    if (window.__pmsReceiptShortcutsReady) return;
    window.__pmsReceiptShortcutsReady = true;

    document.addEventListener('keydown', function (event) {
        const newSale = document.getElementById('receipt-new');
        const printReceipt = document.getElementById('receipt-print');
        if (!newSale && !printReceipt) return;

        if (event.key === 'F9' && newSale) {
            event.preventDefault();
            newSale.click();
            return;
        }
        if (event.ctrlKey && (event.key === 'p' || event.key === 'P') && printReceipt) {
            event.preventDefault();
            printReceipt.click();
        }
    });
})();
