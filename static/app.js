'use strict';

const one = (selector, root = document) => root.querySelector(selector);
const all = (selector, root = document) => root.querySelectorAll(selector);
const motion = matchMedia('(prefers-reduced-motion: no-preference)');
const theme = one('.theme');
function describeTheme() {
  const dark = document.documentElement.dataset.theme === 'dark';
  theme.title = dark ? '切换到浅色模式' : '切换到深色模式';
  theme.setAttribute('aria-label', theme.title);
}
if (theme) {
  describeTheme();
  theme.addEventListener('click', () => {
    const root = document.documentElement;
    root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem('drive.theme', root.dataset.theme); } catch {}
    describeTheme();
  });
}

const toggle = one('.nav-toggle');
const sidebar = one('#sidebar');
const search = one('#search-query');

function navigation(open) {
  document.body.classList.toggle('nav-open', open);
  toggle.setAttribute('aria-expanded', String(open));
  if (open) one('a', sidebar).focus();
  else toggle.focus();
}

toggle?.addEventListener('click', () => navigation(!document.body.classList.contains('nav-open')));
one('.shade')?.addEventListener('click', () => navigation(false));
sidebar?.addEventListener('focusout', event => {
  if (document.body.classList.contains('nav-open') && event.relatedTarget &&
      !sidebar.contains(event.relatedTarget) && event.relatedTarget !== toggle) navigation(false);
});

function closeMenus(except) {
  all('details.menu[open]').forEach(menu => {
    if (menu !== except) menu.open = false;
  });
}

document.addEventListener('click', event => {
  const target = event.target;
  closeMenus(target.closest('details.menu'));
  const opener = target.closest('[data-open]');
  if (opener) document.getElementById(opener.dataset.open).showModal();
  if (target.closest('[data-close]')) target.closest('dialog').close();
  if (target.closest('.flash button')) target.closest('.flash').remove();
});
document.addEventListener('keydown', event => {
  if (one('dialog[open]')) return;
  if (event.key === 'Escape') {
    one('.menu[open] summary')?.focus();
    closeMenus();
    if (document.body.classList.contains('nav-open')) navigation(false);
  }
  if (event.key === '/' && search && !event.ctrlKey && !event.altKey && !event.metaKey &&
      !event.target.closest('input, textarea, select, [contenteditable]')) {
    event.preventDefault();
    closeMenus();
    search.select();
  }
});

all('.menu').forEach(menu => {
  menu.addEventListener('toggle', () => {
    if (!menu.open) return;
    const dropdown = one('.dropdown', menu);
    const box = menu.getBoundingClientRect();
    dropdown.classList.toggle('above',
      box.bottom + dropdown.offsetHeight + 12 > innerHeight && box.top > dropdown.offsetHeight + 12);
    dropdown.classList.toggle('align-left', box.right < dropdown.offsetWidth + 10);
  });
  menu.addEventListener('focusout', event => {
    if (event.relatedTarget && !menu.contains(event.relatedTarget)) menu.open = false;
  });
});

all('form[data-confirm]').forEach(form => {
  form.addEventListener('submit', event => {
    if (!confirm(form.dataset.confirm)) event.preventDefault();
  });
});

all('.table-frame table').forEach(table => {
  const headings = Array.from(all('th', table), th => th.textContent);
  all('tbody tr', table).forEach(row => {
    Array.from(row.cells).forEach((cell, i) => {
      if (cell.colSpan === 1) cell.dataset.label = headings[i];
    });
  });
});

all('input[type=password]').forEach(input => {
  const box = document.createElement('span');
  box.className = 'secret';
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'icon-btn';
  const svg = one('.theme .icon').cloneNode(true);
  button.append(svg);
  const use = one('use', svg);
  const sprite = use.getAttribute('href').split('#')[0];
  function reveal(visible) {
    input.type = visible ? 'text' : 'password';
    use.setAttribute('href', sprite + (visible ? '#EyeOff' : '#Eye'));
    button.setAttribute('aria-label', visible ? '隐藏密码' : '显示密码');
  }
  reveal(false);
  button.addEventListener('click', () => reveal(input.type === 'password'));
  input.before(box);
  box.append(input, button);
});

const filePane = one('.file-pane');
if (filePane) {
  const views = all('[data-view]');
  function display(grid) {
    filePane.classList.toggle('grid', grid);
    views.forEach(b => b.setAttribute('aria-pressed', String(grid === (b.dataset.view === 'grid'))));
  }
  try { display(localStorage.getItem('drive.view') === 'grid'); } catch {}
  views.forEach(button => button.addEventListener('click', () => {
    display(button.dataset.view === 'grid');
    try { localStorage.setItem('drive.view', button.dataset.view); } catch {}
    if (motion.matches) all('.item').forEach((item, i) => item.animate(
      [{ opacity: 0.35, transform: 'translateY(5px)' }, { opacity: 1, transform: 'none' }],
      { duration: 175, delay: Math.min(i, 8) * 15, easing: 'ease-out' }
    ));
  }));
  const info = one('#info');
  all('.file-icon').forEach(icon => {
    const file = one('.filename', icon.parentElement);
    const ext = file.textContent.split('.').at(-1).toLowerCase();
    icon.dataset.ext = ext;
    icon.textContent = ({ jpeg: 'JPG', docx: 'DOC', xlsx: 'XLS' })[ext] || ext.toUpperCase();
    const item = file.closest('.item');
    icon.addEventListener('click', () => file.click());
    file.addEventListener('click', () => {
      one('#info-name').textContent = file.textContent;
      one('#info-type').textContent = ext.toUpperCase();
      one('#info-size').textContent = one('.size', item).textContent;
      one('#info-time').textContent = one('time', item).textContent;
      one('#info-folder').href = file.dataset.location;
      one('#info-folder').textContent = file.dataset.folder;
      one('#info-detail').href = file.dataset.detail;
      one('#info-share').href = one('.send', item).href;
      one('#info-download').href = one('.download', item).href;
      info.showModal();
    });
  });
}

const upload = one('#upload');
if (upload) {
  const input = one('#upload-file');
  const chosen = one('#chosen');
  const hint = one('#drag-hint');
  const error = one('#upload-error');
  const confirmExe = one('[name=confirm_executable]');
  const initial = chosen.textContent;
  function select(message = '') {
    const files = Array.from(input.files);
    const total = files.reduce((sum, file) => sum + file.size, 0);
    if (files.length > Number(input.dataset.maxFiles)) message = '所选文件过多，请分批上传。';
    if (total > Number(input.dataset.maxBytes)) message = '文件总大小超过限制，请分批上传。';
    input.setCustomValidity(message);
    chosen.textContent = files.length > 1 ? `已选择 ${files.length} 个文件` : files[0]?.name || initial;
    error.hidden = !message;
    error.textContent = message;
    confirmExe.checked = false;
    confirmExe.required = files.some(file => /\.exe$/i.test(file.name.trim()));
    confirmExe.parentElement.hidden = !confirmExe.required;
    one('.drop-zone').classList.toggle('selected', files.length > 0);
  }
  input.addEventListener('change', () => select());
  upload.addEventListener('close', () => {
    if (upload.open) return;
    input.value = '';
    select();
  });
  one('form', upload).addEventListener('submit', () => {
    const submit = one('[type=submit]', upload);
    submit.disabled = true;
    submit.textContent = '上传中…';
  });
  addEventListener('pageshow', () => {
    const submit = one('[type=submit]', upload);
    if (submit.disabled) {
      submit.disabled = false;
      submit.textContent = '上传';
    }
  });
  document.addEventListener('dragover', event => {
    if (!event.dataTransfer.types.includes('Files')) return;
    event.preventDefault();
    if (!one('dialog[open]')) hint.hidden = false;
  });
  document.addEventListener('dragleave', event => {
    if (!event.relatedTarget) hint.hidden = true;
  });
  document.addEventListener('drop', event => {
    if (!event.dataTransfer.types.includes('Files')) return;
    event.preventDefault();
    hint.hidden = true;
    if (one('dialog[open]:not(#upload)')) return;
    if (!upload.open) upload.showModal();
    const files = event.dataTransfer.files;
    if (!files.length || Array.from(event.dataTransfer.items).some(item => item.webkitGetAsEntry?.()?.isDirectory)) {
      input.value = '';
      select('请选择文件，暂不支持上传文件夹。');
      return;
    }
    input.files = files;
    select();
  });
}

const copy = one('#copy-link');
copy?.addEventListener('click', async () => {
  const address = one('#share-address');
  const label = one('span', copy);
  try {
    await navigator.clipboard.writeText(address.value);
    label.textContent = '已复制';
  } catch {
    address.select();
    label.textContent = '请手动复制';
  }
});

const options = one('.share-options');
if (options) {
  const recipient = one('#id_recipient');
  const receipt = one('#id_require_receipt');
  const permission = one('#id_permission');
  const max = one('#id_max_downloads');
  function update() {
    recipient.required = options.dataset.private === 'private' || receipt.checked;
    max.disabled = permission.value === 'view';
    max.closest('.option').hidden = max.disabled;
    one('.recipient small').textContent = recipient.required
      ? '仅此账号可访问链接。'
      : '填写用户名。留空时开放给持有链接的访客。';
    if (receipt.checked) recipient.placeholder = '填写签收人的用户名';
    else recipient.placeholder = recipient.required ? '填写接收人的用户名' : '选填';
  }
  receipt.addEventListener('change', () => {
    if (receipt.checked) permission.value = 'download';
    update();
  });
  permission.addEventListener('change', () => {
    if (permission.value === 'view') receipt.checked = false;
    update();
  });
  update();
}

for (const image of all('[data-preview-image]')) {
  function showPreviewError() {
    image.hidden = true;
    image.parentElement.querySelector('[data-preview-error]').hidden = false;
  }
  image.addEventListener('error', showPreviewError);
  if (image.complete && image.naturalWidth === 0) showPreviewError();
}
