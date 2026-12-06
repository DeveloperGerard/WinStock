(function () {
  const tables = document.querySelectorAll('table[data-live-refresh]');
  if (!tables.length || document.querySelector('meta[name="winstock-offline-snapshot"]')) return;

  async function refreshTable(table) {
    const activeElement = document.activeElement;
    if (
      document.hidden
      || !navigator.onLine
      || (activeElement && activeElement.matches('input, select, textarea'))
      || document.querySelector('.modal.show')
    ) return;

    try {
      const response = await fetch(window.location.href, {
        cache: 'no-store',
        credentials: 'same-origin',
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      });
      if (!response.ok) return;

      const html = await response.text();
      const refreshedDocument = new DOMParser().parseFromString(html, 'text/html');
      const refreshedTable = refreshedDocument.querySelector(`table[data-live-refresh="${table.dataset.liveRefresh}"]`);
      const currentBody = table.tBodies[0];
      const refreshedBody = refreshedTable?.tBodies[0];
      if (!currentBody || !refreshedBody || currentBody.innerHTML === refreshedBody.innerHTML) return;

      currentBody.innerHTML = refreshedBody.innerHTML;
      if (table.dataset.liveCount) {
        const counter = document.querySelector(table.dataset.liveCount);
        const rows = currentBody.querySelectorAll('tr[data-live-row]');
        if (counter) counter.textContent = rows.length;
      }
      table.dispatchEvent(new CustomEvent('winstock:list-updated'));
    } catch (error) {
      // El siguiente ciclo vuelve a intentarlo si la conexión se recupera.
    }
  }

  window.setInterval(() => {
    tables.forEach(refreshTable);
  }, 10000);
})();