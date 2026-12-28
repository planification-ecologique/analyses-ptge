/* Carte « Irrigation » du Diagnostic (Leaflet + fond Plan IGN) : contour du périmètre et indicateur communal choisi
   par boutons radio (un seul à la fois), comme les autres cartes du module ; exportable en PNG (diagnostic.js). */
(function () {
  "use strict";
  var conf = window.CARTE_TERRITOIRE;
  var el = document.getElementById("carte-territoire");
  if (!conf || !el || !window.L) { return; }

  var URL_IGN = "https://data.geopf.fr/wmts?SERVICE=WMTS&VERSION=1.0.0&REQUEST=GetTile" +
    "&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2&STYLE=normal&TILEMATRIXSET=PM" +
    "&FORMAT=image/png&TILEMATRIX={z}&TILECOL={x}&TILEROW={y}";

  var carte = L.map(el, { keyboard: true, preferCanvas: true, zoomSnap: 0.25 });
  el._carte = carte;
  el._conf = { titre: "Irrigation", source: (document.querySelector("#t-carte ~ .source-export") || {}).textContent || "" };
  el._actives = [];
  L.tileLayer(URL_IGN, { minZoom: 6, maxZoom: 16, attribution: "Plan IGN – Géoplateforme · Sandre" }).addTo(carte);
  carte.attributionControl.setPrefix("");

  function fmt(v, d) { return Number(v).toLocaleString("fr-FR", { maximumFractionDigits: d || 0 }); }

  fetch(conf.perimetre).then(function (r) { return r.json(); }).then(function (geo) {
    var strict = L.geoJSON(geo, {
      filter: function (f) { return f.properties.code === "strict"; },
      style: { color: "#161616", weight: 2.5, fill: false }, interactive: false
    }).addTo(carte);
    carte.fitBounds(strict.getBounds(), { padding: [10, 10] });
  });

  /* ---- Indicateurs par commune (choroplèthe) ---- */
  var BLEUS = ["#E8EDFF", "#B1C5F5", "#6A8EE0", "#2F55B8", "#000091"];
  var INDICATEURS = {
    sau_part: { lib: "Part de la commune déclarée à la PAC", unite: "%", f: function (r, p) {
      return Math.min(100, r.sau_rpg_ha / (p.surface_km2 * 100) * 100); } },
    ete_ha: { lib: "Maïs, soja et sorgho", unite: "ha", f: function (r) {
      return Object.values(r.cultures_ete_ha).reduce(function (a, b) { return a + b; }, 0); } },
    ete_part: { lib: "Maïs, soja et sorgho dans la surface PAC", unite: "%", f: function (r) {
      return r.cultures_ete_part * 100; } },
    prairies_part: { lib: "Prairies et estives dans la surface PAC", unite: "%", f: function (r) {
      var g = r.groupes_ha; var s = (g["17"] || 0) + (g["18"] || 0) + (g["19"] || 0);
      return r.sau_rpg_ha ? s / r.sau_rpg_ha * 100 : 0; } },
    part_irr: { src: "irr", lib: "Part de la SAU irriguée (RA 2020)", unite: "%", secret: true, f: function (r) {
      return r.part_irr_ra2020; } },               // null = secret statistique
    irr_ha: { src: "irr", lib: "Surface irriguée estimée", unite: "ha", f: function (r) {
      return r.irr_ha_est; } },
    besoin_mis: { src: "bes", lib: "Besoin net du maïs, année médiane", unite: "mm", f: function (r) {
      return r.besoin_mm.MIS ? r.besoin_mm.MIS.mediane : null; } },
    besoin_mis_p80: { src: "bes", lib: "Besoin net du maïs, 1 année sur 5", unite: "mm", f: function (r) {
      return r.besoin_mm.MIS ? r.besoin_mm.MIS.p80 : null; } },
    rdt_sec_mis: { src: "bes", lib: "Rendement relatif du maïs sans irrigation (Y0/Ymax)", unite: "%", f: function (r) {
      var y = r.rendement_relatif_sec && r.rendement_relatif_sec.MIS; return y ? y.mediane * 100 : null; } },
    volume_p80: { src: "bes", lib: "Volume net théorique, 1 année sur 5", unite: "milliers de m³", f: function (r) {
      return r.volume_m3 ? r.volume_m3.p80 / 1000 : null; } }
  };
  var rpg = null, irr = null, bes = null, communes = null;
  function source(ind) {
    if (ind.src === "irr") { return irr && irr.communes; }
    if (ind.src === "bes") { return bes && bes.communes; }
    return rpg && rpg.donnees;
  }

  /* Classe 0 = valeur nulle (fréquent en montagne) ; classes 1 à 4 = quartiles des valeurs positives. */
  function seuils(valeurs) {
    var v = valeurs.filter(function (x) { return x > 0; }).sort(function (a, b) { return a - b; });
    if (!v.length) { return [0, 0, 0]; }
    return [0.25, 0.5, 0.75].map(function (q) { return v[Math.floor(q * (v.length - 1))]; });
  }
  function classe(v, s) {
    if (v <= 0) { return 0; }
    var i = 0; while (i < s.length && v > s[i]) { i++; } return i + 1;
  }

  function afficher(cle) {
    if (!communes) { return; }
    var zone = document.getElementById("carte-territoire-legende");
    if (zone) { zone.innerHTML = ""; }
    var ind = INDICATEURS[cle];
    var donnees = ind && source(ind);
    if (!ind || !donnees) {
      communes.setStyle({ color: "#666", weight: 0.5, fillOpacity: 0 });
      return;
    }
    var vals = {};
    communes.eachLayer(function (l) {
      var p = l.feature.properties, r = donnees[p.code];
      var v = r ? ind.f(r, p) : null;
      vals[p.code] = (v === undefined) ? null : v;
    });
    var s = seuils(Object.values(vals).filter(function (v) { return v !== null; }));
    communes.eachLayer(function (l) {
      var v = vals[l.feature.properties.code];
      l.setStyle(v === null ? { color: "#999", weight: 0.4, fillColor: ind.secret ? "#BBBBBB" : "#fff", fillOpacity: ind.secret ? 0.7 : 0.5 }
                            : { color: "#fff", weight: 0.4, fillColor: BLEUS[classe(v, s)], fillOpacity: 0.8 });
      l.feature.properties._val = v;
    });
    if (!carte.hasLayer(communes)) { communes.addTo(carte); }
    communes.bringToFront();
    var lib = ["0", "> 0 – " + fmt(s[0], 1), fmt(s[0], 1) + " – " + fmt(s[1], 1), fmt(s[1], 1) + " – " + fmt(s[2], 1), "> " + fmt(s[2], 1)];
    var src = ind.src === "irr" ? "RA 2020 (Agreste) et RPG " + irr.meta.annee_rpg
      : ind.src === "bes" ? bes.meta.source_court + " " + bes.meta.annees[0] + "–" + bes.meta.annees[1] : "RPG " + rpg.meta.annee;
    var h = "<p class='fr-mb-1v'>" + ind.lib + " (" + ind.unite + ") : ";
    for (var i = 0; i < 5; i++) { h += "<span><i class='pastille-couche' style='background:" + BLEUS[i] + ";border-radius:2px'></i>" + lib[i] + "</span>"; }
    h += ind.secret ? "<span><i class='pastille-couche' style='background:#BBBBBB;border-radius:2px'></i>secret statistique</span>"
                    : "<span><i class='pastille-couche' style='background:#fff;border:1px solid #999;border-radius:2px'></i>sans donnée</span>";
    if (zone) { zone.innerHTML = h + "</p><p class='fr-mb-0'>" + src + " · classes : quartiles des valeurs non nulles</p>"; }
  }

  var boite = document.getElementById("indicateur");
  var choix = {
    get value() { var r = boite && boite.querySelector("input[name=indicateur]:checked"); return r ? r.value : ""; }
  };
  function legendeTexte() {
    var r = boite && boite.querySelector("input[name=indicateur]:checked");
    if (!r) { return; }
    var lab = boite.querySelector("label[for='" + r.id + "']");
    document.getElementById("indic-titre").textContent = lab ? lab.textContent : "";
    document.getElementById("indic-desc").textContent = r.dataset.desc || "";
    document.getElementById("indic-methode").textContent = r.dataset.methode || "";
    el._actives = [{ _lib: lab ? lab.textContent : r.value }];
  }
  if (boite) {
    boite.addEventListener("change", function () { legendeTexte(); afficher(choix.value); });
    legendeTexte();
  }

  fetch(conf.communes).then(function (r) { return r.json(); }).then(function (geo) {
    communes = L.geoJSON(geo, {
      style: { color: "#666", weight: 0.5, fillOpacity: 0 },
      onEachFeature: function (f, l) {
        l.bindTooltip(function () {
          var p = f.properties, r = rpg && rpg.donnees[p.code];
          var t = "<strong>" + p.nom + "</strong> (" + p.code + ")<br>" +
            fmt(p.part_strict * 100) + " % dans le bassin · " + fmt(p.part_elargi * 100) + " % dans le périmètre élargi<br>" +
            "Sous-bassin principal : " + p.sous_bassin;
          if (r) {
            var ete = Object.values(r.cultures_ete_ha).reduce(function (a, b) { return a + b; }, 0);
            t += "<br>Surface PAC (RPG " + rpg.meta.annee + ") : " + fmt(r.sau_rpg_ha) + " ha, dont maïs-soja-sorgho " + fmt(ete) + " ha";
          }
          var q = irr && irr.communes[p.code];
          if (q) {
            t += "<br>Part de la SAU irriguée (RA 2020) : " + (q.part_irr_ra2020 === null ? "secret statistique" : fmt(q.part_irr_ra2020, 1) + " %") +
              "<br>Irrigué estimé : " + fmt(q.irr_ha_est) + " ha" + (q.methode === "observe" ? "" : " (imputé : commune sous secret)");
          }
          var b = bes && bes.communes[p.code];
          if (b && b.besoin_mm.MIS) {
            t += "<br>Besoin net maïs (" + bes.meta.source_court + ") : " + fmt(b.besoin_mm.MIS.mediane) + " mm médian, " + fmt(b.besoin_mm.MIS.p80) + " mm 1 an sur 5";
            if (b.volume_m3) { t += "<br>Volume net : " + fmt(b.volume_m3.mediane / 1000) + " milliers de m³ médian, " + fmt(b.volume_m3.p80 / 1000) + " 1 an sur 5"; }
          }
          var ind = INDICATEURS[choix ? choix.value : ""];
          if (ind && p._val !== null && p._val !== undefined) { t += "<br><strong>" + ind.lib + " : " + fmt(p._val, 1) + " " + ind.unite + "</strong>"; }
          return t;
        }, { sticky: true });
      }
    });
    if (choix && choix.value) { afficher(choix.value); }
  });

  if (conf.besoins) {
    fetch(conf.besoins).then(function (r) { return r.json(); }).then(function (d) {
      bes = d;
      if (choix && choix.value) { afficher(choix.value); }
    });
  }
  if (conf.irrigation) {
    fetch(conf.irrigation).then(function (r) { return r.json(); }).then(function (d) {
      irr = d;
      if (choix && choix.value) { afficher(choix.value); }
    });
  }
  if (conf.rpg) {
    fetch(conf.rpg).then(function (r) { return r.json(); }).then(function (d) {
      rpg = d;
      if (choix && choix.value) { afficher(choix.value); }
    });
  }
})();
