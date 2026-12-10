for (const form of document.querySelectorAll('[data-share-form]')) {
  const audience = form.elements.audience;
  const recipient = form.querySelector('[data-recipient]');
  function updateRecipient() {
    recipient.hidden = audience.value !== 'account';
    form.elements.username.required = !recipient.hidden;
  }
  audience.addEventListener('change', updateRecipient);
  updateRecipient();
}

for (const button of document.querySelectorAll('[data-copy]')) {
  button.hidden = false;
  button.addEventListener('click', async () => {
    const field = document.getElementById(button.dataset.copy);
    const hint = document.getElementById('copy-hint');
    try {
      await navigator.clipboard.writeText(field.value);
      hint.textContent = '链接已复制。';
    } catch {
      field.focus();
      field.select();
      hint.textContent = '链接已选中，请手动复制。';
    }
  });
}

for (const form of document.querySelectorAll('[data-confirm]')) {
  form.addEventListener('submit', (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
}

for (const image of document.querySelectorAll('[data-preview-image]')) {
  function showPreviewError() {
    image.hidden = true;
    image.parentElement.querySelector('[data-preview-error]').hidden = false;
  }
  image.addEventListener('error', showPreviewError);
  if (image.complete && image.naturalWidth === 0) showPreviewError();
}
