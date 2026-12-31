// Loaded in every page the form agent opens. Until Job Radar unlocks it (only after your
// approval of this exact version), no form on the page can be submitted.
(() => {
  window.__jrAllowSubmit = false;
  const held = (form) => {
    if (window.__jrAllowSubmit) return false;
    console.warn('[job-radar] envío retenido: falta tu aprobación');
    return true;
  };
  document.addEventListener('submit', (event) => {
    if (held(event.target)) { event.preventDefault(); event.stopImmediatePropagation(); }
  }, true);
  const nativeSubmit = HTMLFormElement.prototype.submit;
  const nativeRequest = HTMLFormElement.prototype.requestSubmit;
  HTMLFormElement.prototype.submit = function () { if (!held(this)) return nativeSubmit.call(this); };
  HTMLFormElement.prototype.requestSubmit = function (...args) { if (!held(this)) return nativeRequest.apply(this, args); };
})();
