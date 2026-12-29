/* Renders the Safe Sight Fresh Bug-Fix Index from data/leaderboard.json.
   The HTML ships with the Dec 2026 table as a fallback; this script replaces it
   with whatever the JSON holds, so a monthly refresh only regenerates the JSON. */
(function () {
  "use strict";

  var LANGS = ["Go", "Python", "JavaScript", "TypeScript"];

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function pct(v) { return v == null ? "&mdash;" : Number(v).toFixed(1) + "%"; }
  function dash(v) { return v == null || v === "" ? "&mdash;" : esc(v); }

  function rowHtml(e, slice) {
    var cls = e.kind === "model" ? (e.status === "pending" ? "pending" : "model") : "ref";
    var sub = e.kind === "model"
      ? esc(e.organization) + " &middot; LLM agent"
      : esc(e.agent_type.replace(/\s*\(.*\)\s*/, "") || e.agent_type);
    var html = '<tr class="' + cls + '">';
    html += "<td>" + (e.rank == null ? "&mdash;" : esc(e.rank)) + "</td>";
    html += '<td><strong>' + esc(e.model) + '</strong><span class="sub">' + sub + "</span></td>";
    html += "<td>" + esc(slice.label) + "</td>";
    if (e.status === "pending") {
      var note = (e.notes || "Pending").replace(/^Pending:\s*/i, "Pending: ");
      html += '<td class="num" colspan="6">' + esc(note) + "</td>";
    } else {
      var score = pct(e.resolved_pct);
      if (e.kind === "model" && e.resolved_pct != null) {
        score = '<span class="bar" style="--p:' + Number(e.resolved_pct) + '%"></span>' + score;
      }
      html += '<td class="num">' + esc(e.resolved) + "/" + esc(e.total || slice.tasks) + "</td>";
      html += '<td class="num">' + score + "</td>";
      LANGS.forEach(function (l) { html += '<td class="num">' + pct(e.by_language_pct ? e.by_language_pct[l] : null) + "</td>"; });
    }
    html += "<td>" + esc(e.harness) + "</td>";
    html += '<td class="num">' + dash(e.max_steps) + "</td>";
    html += "<td>" + esc(e.date) + "</td>";
    html += "</tr>";
    return html;
  }

  function fmtDate(iso) {
    if (!iso) return "";
    var d = new Date(iso + "T00:00:00Z");
    return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
  }

  function langText(by) {
    if (!by) return "";
    return [["go", "Go"], ["python", "Python"], ["typescript", "TypeScript"], ["javascript", "JavaScript"]]
      .filter(function (p) { return by[p[0]]; })
      .map(function (p) { return p[1] + " " + by[p[0]]; })
      .join(", ");
  }

  function render(data, month) {
    var slice = data.slices.filter(function (s) { return s.month === month; })[0] || data.slices[0];
    if (!slice) return;
    document.getElementById("board-body").innerHTML = slice.entries.map(function (e) { return rowHtml(e, slice); }).join("");

    var meta = slice.month + " slice";
    if (slice.tasks) meta += ": " + slice.tasks + " tasks";
    if (slice.repos) meta += " from " + slice.repos + " repositories";
    if (slice.merged_from) meta += ". Pull requests merged " + slice.merged_from + " to " + slice.merged_to;
    var lt = langText(slice.by_language);
    if (lt) meta += ". " + lt;
    document.getElementById("slice-meta").textContent = meta + ".";

    var set = function (k, v) { var el = document.querySelector('[data-fact="' + k + '"]'); if (el && v) el.textContent = v; };
    set("slice", slice.label);
    set("tasks", slice.tasks);
    set("best", slice.best_model ? slice.best_model + ", " + Number(slice.best_model_pct).toFixed(1) + "%" : "No scored model yet");
    set("updated", data.results_updated);

    var card = document.getElementById("slice-card");
    if (card && slice.tasks) {
      var lic = slice.by_license ? Object.keys(slice.by_license).map(function (k) { return k + " " + slice.by_license[k]; }).join(", ") : "";
      card.innerHTML = "<h3>" + esc(slice.label) + " slice</h3><ul class=\"kv\">" +
        "<li><span>Tasks</span><strong>" + esc(slice.tasks) + "</strong></li>" +
        (slice.repos ? "<li><span>Repositories</span><strong>" + esc(slice.repos) + "</strong></li>" : "") +
        (lt ? "<li><span>Languages</span><strong>" + esc(lt) + "</strong></li>" : "") +
        (lic ? "<li><span>Licenses</span><strong>" + esc(lic) + "</strong></li>" : "") +
        (slice.merged_from ? "<li><span>Merged</span><strong>" + esc(fmtDate(slice.merged_from)) + " &ndash; " + esc(fmtDate(slice.merged_to)) + "</strong></li>" : "") +
        (slice.fail_to_pass_tests ? "<li><span>Tests</span><strong>" + esc(slice.fail_to_pass_tests) + " fail-to-pass, " + Number(slice.pass_to_pass_tests).toLocaleString("en-US") + " pass-to-pass</strong></li>" : "") +
        "</ul>";
    }
  }

  fetch("data/leaderboard.json", { cache: "no-cache" })
    .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
    .then(function (data) {
      var sel = document.getElementById("slice");
      sel.innerHTML = data.slices.map(function (s) {
        return '<option value="' + esc(s.month) + '">' + esc(s.label) + " (" + esc(s.month) + ")</option>";
      }).join("");
      sel.addEventListener("change", function () { render(data, sel.value); });
      render(data, data.latest_slice);
    })
    .catch(function () { /* keep the fallback table in the HTML */ });
})();
