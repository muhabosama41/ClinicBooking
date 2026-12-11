/* Rule-based clinic assistant. Questions and answers come from the server (backend/chatbot.py). */
(function () {
  var root = document.getElementById("chat");
  if (!root) return;
  var $ = function (id) { return document.getElementById(id); };
  var fab = $("chat-fab"), panel = $("chat-panel"), log = $("chat-log"), chips = $("chat-chips");
  var form = $("chat-form"), input = $("chat-input"), langBtn = $("chat-lang");
  var token = document.querySelector('meta[name="csrf-token"]').getAttribute("content");
  var lang = "en", menu = null, started = false;

  function add(text, who) {
    var d = document.createElement("div");
    d.className = "msg " + who;
    d.textContent = text;
    log.appendChild(d);
    log.scrollTop = log.scrollHeight;
  }

  function chip(label, cls, onClick) {
    var b = document.createElement("button");
    b.type = "button"; b.textContent = label; if (cls) b.className = cls;
    b.addEventListener("click", onClick);
    chips.appendChild(b);
  }

  function showCategories() {
    chips.innerHTML = "";
    menu.categories.forEach(function (c, i) { chip(c.title, "cat", function () { showQuestions(i); }); });
  }

  function showQuestions(i) {
    chips.innerHTML = "";
    chip("‹ " + menu.back, "cat", showCategories);
    menu.categories[i].items.forEach(function (q) { chip(q.label, "", function () { ask({ intent: q.intent }, q.label); }); });
  }

  function applyLang() {
    root.classList.toggle("rtl", lang === "ar");
    langBtn.textContent = lang === "ar" ? "EN" : "عربي";
    $("chat-title").textContent = menu.title;
    input.placeholder = menu.placeholder;
    $("chat-send").textContent = menu.send;
  }

  function loadMenu(greet) {
    return fetch(root.getAttribute("data-menu-url") + "?lang=" + lang, { credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (m) { menu = m; applyLang(); showCategories(); if (greet) add(m.hello, "bot"); });
  }

  function ask(payload, shown) {
    add(shown, "me");
    payload.lang = lang;
    fetch(root.getAttribute("data-ask-url"), {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
      body: JSON.stringify(payload)
    }).then(function (r) { return r.json(); })
      .then(function (d) {
        add(d.reply, "bot");
        if (d.lang !== lang) { lang = d.lang; loadMenu(false); }
      })
      .catch(function () { add(lang === "ar" ? "حصلت مشكلة. جرّب تاني." : "Something went wrong. Try again.", "bot"); });
  }

  function open(show) {
    panel.hidden = !show;
    fab.setAttribute("aria-expanded", show);
    if (show) {
      if (!started) { started = true; loadMenu(true); }
      input.focus();
    } else { fab.focus(); }
  }

  fab.addEventListener("click", function () { open(panel.hidden); });
  $("chat-close").addEventListener("click", function () { open(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !panel.hidden) open(false); });
  langBtn.addEventListener("click", function () {
    lang = lang === "ar" ? "en" : "ar";
    loadMenu(false).then(function () { add(menu.hello, "bot"); });
  });
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var text = input.value.trim();
    if (!text) return;
    input.value = "";
    ask({ message: text }, text);
  });
})();
