"use strict";

const form = document.querySelector("#share-entry");
const shareStatus = document.querySelector("#share-status");
const legacy = window.location.pathname.match(/^\/s\/([A-Za-z0-9_-]{43})\//);
const token = legacy ? legacy[1] : window.location.hash.slice(1);

if (/^[A-Za-z0-9_-]{43}$/.test(token)) {
  window.history.replaceState(null, "", form.action);
  form.elements.token.value = token;
  form.requestSubmit();
} else {
  shareStatus.textContent = "链接不完整，请打开分享者发送的完整链接。";
}
