// Apply the user's choice before the first paint.
try {
  if (localStorage.getItem('drive.theme') === 'dark') {
    document.documentElement.dataset.theme = 'dark';
  }
} catch {
  // Storage can be disabled in private browsing.
}
