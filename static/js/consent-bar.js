/* Copied from the m7kni hub with its comments removed. Change it there, then copy again. */
(function () {
  "use strict";

  var PURPOSE = "analytics";

  
  var COOKIES = ["zaraz-consent", "cf_consent"];

  
  function choiceMade() {
    var jar = document.cookie.split("; ");
    for (var i = 0; i < COOKIES.length; i++) {
      var prefix = COOKIES[i] + "=";
      var raw = null;
      for (var j = 0; j < jar.length; j++) {
        if (jar[j].indexOf(prefix) === 0) { raw = jar[j]; break; }
      }
      if (!raw) continue;
      var value = raw.slice(prefix.length);
      if (!value) continue;
      try {
        var parsed;
        try {
          parsed = JSON.parse(decodeURIComponent(value));
        } catch (e) {
          parsed = JSON.parse(value);
        }
        if (parsed && typeof parsed[PURPOSE] === "boolean") return true;
      } catch (e) {
        
      }
    }
    return false;
  }

  function build() {
    var bar = document.createElement("div");
    bar.className = "m7-cookiebar";
    bar.hidden = true;
    bar.setAttribute("role", "region");
    bar.setAttribute("aria-label", "Cookies");
    bar.innerHTML =
      '<div class="m7-cookiebar__inner">' +
        '<p class="m7-cookiebar__text">We use Google Analytics to see which pages get read. ' +
        'It does not run unless you agree, and saying no changes nothing about how the site ' +
        'works. <a href="/privacy/">Privacy policy</a>.</p>' +
        '<div class="m7-cookiebar__actions">' +
          '<button type="button" class="m7-cookiebar__btn m7-cookiebar__btn--reject" data-consent="reject">Reject</button>' +
          '<button type="button" class="m7-cookiebar__btn m7-cookiebar__btn--accept" data-consent="accept">Accept</button>' +
        '</div>' +
      '</div>';

    bar.addEventListener("click", function (event) {
      var action = event.target.getAttribute && event.target.getAttribute("data-consent");
      if (!action) return;
      var granted = action === "accept";
      window.zaraz.consent.setAll(granted);
      if (granted && window.zaraz.consent.sendQueuedEvents) {
        window.zaraz.consent.sendQueuedEvents();
      }
      hide(bar);
    });
    bar.tabIndex = -1;
    bar.addEventListener("focusin", function (event) {
      var from = event.relatedTarget;
      if (from && from !== document.body && !bar.contains(from)) bar.returnTo = from;
    });
    bar.addEventListener("keydown", function (event) {
      if (event.key !== "Escape" || !choiceMade()) return;
      event.preventDefault();
      hide(bar);
    });
    if (window.ResizeObserver) {
      new window.ResizeObserver(function () {
        if (bar.classList.contains("is-open")) reserve(bar.offsetHeight);
      }).observe(bar);
    }

    document.body.appendChild(bar);
    return bar;
  }

  
  function addManageControl() {
    var host = document.querySelector(".md-copyright") || document.body;
    if (host.querySelector("[data-consent-open]")) return;
    var button = document.createElement("button");
    button.type = "button";
    button.className = "m7-cookiebar-manage";
    button.setAttribute("data-consent-open", "");
    button.textContent = "Manage cookies";
    host.appendChild(button);
  }

  
  function reserve(height) {
    var value = height ? height + "px" : "";
    document.documentElement.style.scrollPaddingBottom = value;
    document.body.style.paddingBottom = value;
  }

  function show(bar) {
    bar.hidden = false;
    reserve(bar.offsetHeight);
    requestAnimationFrame(function () { bar.classList.add("is-open"); });
  }

  
  function handBackFocus(bar) {
    var target = bar.returnTo;
    bar.returnTo = null;
    if (!bar.contains(document.activeElement)) return;
    if (target && target.isConnected && target.getClientRects().length) {
      target.focus();
      return;
    }
    var main = document.querySelector("main");
    if (!main) return;
    if (!main.hasAttribute("tabindex")) main.setAttribute("tabindex", "-1");
    main.focus({ preventScroll: true });
  }

  function hide(bar) {
    handBackFocus(bar);
    reserve(0);
    bar.classList.remove("is-open");
    setTimeout(function () {
      if (!bar.classList.contains("is-open")) bar.hidden = true;
    }, 320);
  }

  function start() {
    var bar = build();
    addManageControl();
    if (!choiceMade()) show(bar);

    document.addEventListener("click", function (event) {
      var trigger = event.target.closest && event.target.closest("[data-consent-open]");
      if (!trigger) return;
      event.preventDefault();
      show(bar);
      bar.focus({ preventScroll: true });
      bar.returnTo = trigger;
    });
  }

  function boot() {
    if (window.zaraz && window.zaraz.consent && window.zaraz.consent.APIReady) {
      start();
    } else {
      document.addEventListener("zarazConsentAPIReady", start, { once: true });
    }
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot, { once: true });
  } else {
    boot();
  }
})();
