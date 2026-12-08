(() => {
  const form = document.getElementById('firstAccessForm');
  const username = document.getElementById('firstUsername');
  const temporaryPassword = document.getElementById('temporaryPassword');
  const newPassword = document.getElementById('newPassword');
  const confirmation = document.getElementById('confirmPassword');
  const error = document.getElementById('firstAccessError');
  const button = document.getElementById('firstAccessSubmit');
  try {
    const saved = sessionStorage.getItem('duarte-first-access-username');
    if (saved) {
      username.value = saved;
      sessionStorage.removeItem('duarte-first-access-username');
      temporaryPassword.focus();
    }
  } catch (_) {}

  form.addEventListener('submit', async event => {
    event.preventDefault();
    error.hidden = true;
    if (!form.reportValidity()) return;
    if (newPassword.value !== confirmation.value) {
      error.textContent = 'A confirmação da nova senha não confere.';
      error.hidden = false;
      confirmation.focus();
      return;
    }
    button.disabled = true;
    button.classList.add('is-loading');
    button.setAttribute('aria-busy', 'true');
    try {
      const response = await fetch('/api/password/first-access', {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
        credentials: 'same-origin',
        cache: 'no-store',
        body: JSON.stringify({
          username: username.value.trim(),
          temporaryPassword: temporaryPassword.value,
          newPassword: newPassword.value,
          confirmPassword: confirmation.value
        })
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        error.textContent = result.error || 'Não foi possível concluir. Confira os dados e tente novamente.';
        error.hidden = false;
        return;
      }
      window.location.replace(result.redirect || '/painelgeral.html');
    } catch (_) {
      error.textContent = 'Não foi possível conectar ao servidor. Verifique sua conexão e tente novamente.';
      error.hidden = false;
    } finally {
      button.disabled = false;
      button.classList.remove('is-loading');
      button.removeAttribute('aria-busy');
    }
  });
})();
