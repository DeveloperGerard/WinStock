(function () {
  const logoutLink = document.getElementById('logout-link');

  if (!logoutLink) return;

  let idleTimeout;
  const resetIdleTimeout = () => {
    window.clearTimeout(idleTimeout);
    idleTimeout = window.setTimeout(() => logoutLink.click(), 15 * 60 * 1000);
  };

  ['mousemove', 'keydown', 'click', 'scroll', 'touchstart'].forEach(
    (event) => document.addEventListener(event, resetIdleTimeout, { passive: true })
  );
  resetIdleTimeout();
})();
