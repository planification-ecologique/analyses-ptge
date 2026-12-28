/* Module Diagnostic : cartes à couches cochables (Leaflet), export PNG des cartes et des graphiques, impression de l'onglet.
   Chaque carte lit sa configuration dans data-conf (app.py, _carte) ; les couches GeoJSON sont celles extraites
   par outils/diagnostic_extraire.py, les couches WMS viennent des services nationaux (Sandre, OFB, BRGM). */
(function () {
  "use strict";
  if (!window.L) { return; }
  var URL_IGN = "https://data.geopf.fr/wmts?SERVICE=WMTS&VERSION=1.0.0&REQUEST=GetTile" +
    "&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2&STYLE=normal&TILEMATRIXSET=PM" +
    "&FORMAT=image/png&TILEMATRIX={z}&TILECOL={x}&TILEROW={y}";
  var cache = {};
  function charger(url) {
    if (!cache[url]) { cache[url] = fetch(url).then(function (r) { if (!r.ok) { throw new Error(r.status); } return r.json(); }); }
    return cache[url];
  }
  function fmt(v) {
    if (typeof v === "number") { return v.toLocaleString("fr-FR", { maximumFractionDigits: Math.abs(v) < 10 ? 2 : 0 }); }
    return v === true ? "oui" : v === false ? "non" : String(v);
  }
  function infobulle(props, info) {
    return info.filter(function (x) { return props[x[0]] !== undefined && props[x[0]] !== null && props[x[0]] !== ""; })
      .map(function (x) { return x[1] ? fmt(props[x[0]]) + " " + x[1] : "<strong>" + fmt(props[x[0]]) + "</strong>"; }).join("<br>");
  }
  function classes(valeurs, n) {
    var v = valeurs.filter(function (x) { return typeof x === "number" && isFinite(x); }).sort(function (a, b) { return a - b; });
    var out = [];
    for (var i = 1; i < n; i++) { out.push(v[Math.floor(i * v.length / n)]); }
    return out;
  }
  function classe(x, seuils) { var i = 0; while (i < seuils.length && x > seuils[i]) { i++; } return i; }

  function couche(c, geo, legende) {
    var props = geo.features.map(function (f) { return f.properties; });
    var couleurDe, seuils = null;
    if (c.num) {
      seuils = classes(props.map(function (p) { return p[c.num.prop]; }), c.num.couleurs.length);
      couleurDe = function (p) { var x = p[c.num.prop]; return typeof x === "number" ? c.num.couleurs[classe(x, seuils)] : "#E5E5E5"; };
    } else if (c.cat) {
      couleurDe = function (p) { return (c.couleurs || {})[String(p[c.cat])] || c.couleur || "#929292"; };
    } else {
      couleurDe = function () { return c.couleur || "#000091"; };
    }
    var tmax = 0;
    if (c.taille) { props.forEach(function (p) { tmax = Math.max(tmax, +p[c.taille] || 0); }); }
    if (c.filtre_exclu) {
      geo = { type: "FeatureCollection", features: geo.features.filter(function (f) { return c.filtre_exclu.indexOf(f.properties[c.cat]) < 0; }) };
      props = geo.features.map(function (f) { return f.properties; });
    }
    var lay = L.geoJSON(geo, {
      pointToLayer: function (f, ll) {
        var r = c.rayon || 4;
        if (c.taille && tmax) { r = Math.max(2.5, Math.sqrt((+f.properties[c.taille] || 0) / tmax) * 14); }
        return L.circleMarker(ll, { radius: r, color: "#fff", weight: 1, fillColor: couleurDe(f.properties), fillOpacity: 0.85 });
      },
      style: function (f) {
        var col = couleurDe(f.properties);
        if (c.type === "lignes") {
          var ep = c.epaisseurs ? (c.epaisseurs[String(f.properties[c.cat])] || 1.5) : 2;
          return { color: col, weight: ep, opacity: 0.9 };
        }
        return { color: "#fff", weight: 0.6, fillColor: col, fillOpacity: 0.65 };
      },
      onEachFeature: function (f, l) { if (c.info) { l.bindTooltip(infobulle(f.properties, c.info), { sticky: true }); } }
    });
    // légende de la couche
    var items = [];
    if (seuils) {
      var bornes = [null].concat(seuils).concat([null]);
      c.num.couleurs.forEach(function (col, i) {
        var a = bornes[i], b = bornes[i + 1];
        items.push([col, (a === null ? "< " + fmt(b) : b === null ? "> " + fmt(a) : fmt(a) + " – " + fmt(b)) + " " + c.num.unite]);
      });
    } else if (c.cat && c.couleurs) {
      var vus = {};
      props.forEach(function (p) { vus[String(p[c.cat])] = (vus[String(p[c.cat])] || 0) + 1; });
      Object.keys(c.couleurs).forEach(function (k) {
        if (vus[k]) { items.push([c.couleurs[k], (c.libelles_cat || {})[k] || (k === "true" ? "barrage" : k === "false" ? "seuil, autre ouvrage" : k)]); }
      });
    }
    lay._legende = items;
    lay._n = geo.features.length;
    return lay;
  }

  function initCarte(el) {
    var conf = JSON.parse(el.dataset.conf);
    var carte = L.map(el, { keyboard: true, preferCanvas: true, zoomSnap: 0.25 });
    el._carte = carte; el._conf = conf;
    L.tileLayer(URL_IGN, { minZoom: 6, maxZoom: 16, crossOrigin: "anonymous", attribution: "Plan IGN – Géoplateforme" }).addTo(carte);
    carte.attributionControl.setPrefix("");
    var panneau = document.getElementById(el.id + "-couches");
    var legende = document.getElementById(el.id + "-legende");
    function majLegende() {
      if (!legende) { return; }
      var h = "";
      (el._actives || []).forEach(function (l) {
        if (l._legende && l._legende.length) {
          h += "<p class='fr-mb-1v'>" + l._lib + " : " + l._legende.map(function (x) {
            return "<span><span class='pastille-couche' style='background:" + x[0] + "'></span>" + x[1] + "</span>"; }).join("") + "</p>";
        }
      });
      legende.innerHTML = h;
    }
    el._actives = [];
    function ajouterCase(lib, couleur, visible, lay, groupe) {
      if (!panneau) { if (visible) { lay.addTo(carte); } return; }
      var id = el.id + "-c" + panneau.children.length;
      var lab = document.createElement("label");
      lab.innerHTML = "<input type='" + (groupe ? "radio" : "checkbox") + "' id='" + id + "'" + (groupe ? " name='" + el.id + groupe + "'" : "") +
        (visible ? " checked" : "") + "><span class='pastille-couche' style='background:" + couleur + "'></span>" + lib;
      panneau.appendChild(lab);
      lay._lib = lib;
      var inp = lab.querySelector("input");
      function regler() {
        if (inp.checked) { lay.addTo(carte); if (el._actives.indexOf(lay) < 0) { el._actives.push(lay); } }
        else { carte.removeLayer(lay); el._actives = el._actives.filter(function (x) { return x !== lay; }); }
        majLegende();
      }
      inp.addEventListener("change", function () {
        if (groupe) { panneau.querySelectorAll("input[name='" + el.id + groupe + "']").forEach(function (o) { o.dispatchEvent(new Event("regler")); }); }
        regler();
      });
      inp.addEventListener("regler", regler);
      if (visible) { regler(); }
    }
    (conf.wms || []).forEach(function (w) {
      var lay = L.tileLayer.wms(w.url, { layers: w.layers, format: "image/png", transparent: true, version: "1.3.0", opacity: w.opacite || 0.7,
                                        crossOrigin: "anonymous", attribution: w.lib });
      ajouterCase(w.lib, "#9DB4E8", w.visible, lay);
    });
    charger(conf.perimetre).then(function (geo) {
      var per = L.geoJSON(geo, { filter: function (f) { return f.properties.code === "strict"; },
                                  style: { color: "#161616", weight: 2.5, fill: false }, interactive: false }).addTo(carte);
      if (!per.getLayers().length) {
        per = L.geoJSON(geo, { filter: function (f) { return f.properties.nature === "perimetre"; },
                               style: { color: "#161616", weight: 2.5, fill: false }, interactive: false }).addTo(carte);
      }
      carte.fitBounds(per.getBounds(), { padding: [8, 8] });
    }).catch(function () { carte.setView([46.6, 2.5], 6); });
    conf.couches.forEach(function (c) {
      charger(c.url).then(function (geo) {
        var lay = couche(c, geo);
        var col = c.couleur || (c.num ? c.num.couleurs[3] : c.couleurs ? c.couleurs[Object.keys(c.couleurs)[0]] : "#000091");
        ajouterCase(c.lib + " (" + lay._n.toLocaleString("fr-FR") + ")", col, c.visible, lay, c.groupe);
      }).catch(function () {
        if (panneau) { var p = document.createElement("p"); p.className = "fr-text--xs fr-mb-0"; p.textContent = c.lib + " : couche non disponible"; panneau.appendChild(p); }
      });
    });
  }

  /* ---- Graphique en rectangles (treemap) : un rectangle par sous-bassin, découpé par usage ---- */
  function squarify(items, x, y, w, h) {
    // items triés par valeur décroissante ; renvoie [{item, x, y, w, h}] (algorithme « squarified », Bruls et al. 2000)
    var out = [], total = items.reduce(function (a, b) { return a + b.v; }, 0);
    if (!total) { return out; }
    var restant = items.slice(), aire = w * h;
    function pire(ligne, cote) {
      var s = ligne.reduce(function (a, b) { return a + b.a; }, 0), mx = 0, mn = Infinity;
      ligne.forEach(function (r) { mx = Math.max(mx, r.a); mn = Math.min(mn, r.a); });
      return Math.max(cote * cote * mx / (s * s), (s * s) / (cote * cote * mn));
    }
    var rects = restant.map(function (it) { return { item: it, a: it.v / total * aire }; });
    while (rects.length) {
      var cote = Math.min(w, h), ligne = [rects[0]], i = 1;
      while (i < rects.length && pire(ligne.concat([rects[i]]), cote) <= pire(ligne, cote)) { ligne.push(rects[i]); i++; }
      rects = rects.slice(i);
      var s = ligne.reduce(function (a, b) { return a + b.a; }, 0);
      if (w >= h) {
        var lw = s / h, yy = y;
        ligne.forEach(function (r) { var rh = r.a / lw; out.push({ item: r.item, x: x, y: yy, w: lw, h: rh }); yy += rh; });
        x += lw; w -= lw;
      } else {
        var lh = s / w, xx = x;
        ligne.forEach(function (r) { var rw = r.a / lh; out.push({ item: r.item, x: xx, y: y, w: rw, h: lh }); xx += rw; });
        y += lh; h -= lh;
      }
    }
    return out;
  }
  function initTreemap(cv) {
    var data = JSON.parse(cv.dataset.treemap || "[]");
    cv.style.width = "100%";
    var dpr = window.devicePixelRatio || 1, W = Math.floor(cv.getBoundingClientRect().width) || 600, H = Math.max(260, Math.round(W * 0.42));
    cv.width = W * dpr; cv.height = H * dpr; cv.style.width = W + "px"; cv.style.height = H + "px";
    var ctx = cv.getContext("2d"); ctx.scale(dpr, dpr);
    ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, W, H);
    var groupes = data.map(function (g) { return { g: g, v: g.parts.reduce(function (a, b) { return a + b.v; }, 0) }; })
      .filter(function (x) { return x.v > 0; }).sort(function (a, b) { return b.v - a.v; });
    var zones = [], total = groupes.reduce(function (a, b) { return a + b.v; }, 0);
    squarify(groupes, 0, 0, W, H).forEach(function (r) {
      var entete = r.h > 40 && r.w > 60 ? 18 : 0;
      var parts = r.item.g.parts.slice().sort(function (a, b) { return b.v - a.v; });
      squarify(parts, r.x + 2, r.y + 2 + entete, r.w - 4, r.h - 4 - entete).forEach(function (p) {
        ctx.fillStyle = p.item.couleur; ctx.fillRect(p.x + 1, p.y + 1, Math.max(0, p.w - 2), Math.max(0, p.h - 2));
        zones.push({ x: p.x, y: p.y, w: p.w, h: p.h, sb: r.item.g.nom, lib: p.item.lib, v: p.item.v, tot: r.item.v });
        if (p.w > 70 && p.h > 28) {
          ctx.fillStyle = "#fff"; ctx.font = "11px Marianne, Arial, sans-serif";
          ctx.fillText(fmt(Math.round(p.item.v / 1000)) + " milliers m³", p.x + 6, p.y + 16, p.w - 10);
        }
      });
      ctx.strokeStyle = "#fff"; ctx.lineWidth = 3; ctx.strokeRect(r.x + 1, r.y + 1, r.w - 2, r.h - 2);
      if (entete) {
        ctx.fillStyle = "#161616"; ctx.font = "bold 12px Marianne, Arial, sans-serif";
        ctx.fillText(r.item.g.nom + " · " + fmt(Math.round(100 * r.item.v / total)) + " %", r.x + 5, r.y + 15, r.w - 10);
      }
    });
    var bulle = document.createElement("div"); bulle.className = "treemap-bulle"; bulle.hidden = true;
    cv.parentElement.style.position = "relative"; cv.parentElement.appendChild(bulle);
    cv.addEventListener("mousemove", function (ev) {
      var b = cv.getBoundingClientRect(), mx = ev.clientX - b.left, my = ev.clientY - b.top;
      var z = zones.find(function (z) { return mx >= z.x && mx <= z.x + z.w && my >= z.y && my <= z.y + z.h; });
      if (!z) { bulle.hidden = true; return; }
      bulle.innerHTML = "<strong>" + z.sb + "</strong><br>" + z.lib + " : " + fmt(Math.round(z.v / 1000)) + " milliers de m³ (" +
        fmt(Math.round(100 * z.v / z.tot)) + " % du sous-bassin)";
      bulle.style.left = (cv.offsetLeft + mx + 12) + "px"; bulle.style.top = (cv.offsetTop + my + 12) + "px"; bulle.hidden = false;
    });
    cv.addEventListener("mouseleave", function () { bulle.hidden = true; });
    // légende des usages sous le graphique
    var vus = {}, leg = document.createElement("p"); leg.className = "carte-diag-legende";
    data.forEach(function (g) { g.parts.forEach(function (p) { vus[p.lib] = p.couleur; }); });
    leg.innerHTML = Object.keys(vus).map(function (k) { return "<span><span class='pastille-couche' style='background:" + vus[k] + ";border-radius:2px'></span>" + k + "</span>"; }).join("");
    cv.insertAdjacentElement("afterend", leg);
  }

  /* ---- Export PNG ---- */
  function telecharger(canvas, nom) {
    try {
      var a = document.createElement("a");
      a.download = nom + ".png"; a.href = canvas.toDataURL("image/png"); document.body.appendChild(a); a.click(); a.remove();
    } catch (e) {
      alert("Export impossible : un service cartographique coché n'autorise pas la copie de ses images. Décochez les couches WMS et réessayez.");
    }
  }
  function cartouche(ctx, w, y, titre, source) {
    ctx.fillStyle = "#161616"; ctx.font = "bold 16px Marianne, Arial, sans-serif"; ctx.fillText(titre || "", 10, 22);
    ctx.font = "11px Marianne, Arial, sans-serif"; ctx.fillStyle = "#3A3A3A";
    var mots = (source || "").split(" "), ligne = "", yy = y;
    mots.forEach(function (m) {
      if (ctx.measureText(ligne + m).width > w - 20) { ctx.fillText(ligne, 10, yy); ligne = ""; yy += 14; }
      ligne += m + " ";
    });
    ctx.fillText(ligne, 10, yy);
  }
  function exporterCarte(el) {
    var r = el.getBoundingClientRect(), haut = 32, bas = 60;
    var cv = document.createElement("canvas"); cv.width = r.width; cv.height = r.height + haut + bas;
    var ctx = cv.getContext("2d"); ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, cv.width, cv.height);
    el.querySelectorAll(".leaflet-tile-pane img.leaflet-tile-loaded").forEach(function (img) {
      var b = img.getBoundingClientRect();
      var op = parseFloat(getComputedStyle(img.closest(".leaflet-layer")).opacity || "1");
      ctx.globalAlpha = op; ctx.drawImage(img, b.left - r.left, b.top - r.top + haut, b.width, b.height);
    });
    ctx.globalAlpha = 1;
    el.querySelectorAll(".leaflet-overlay-pane canvas, .leaflet-overlay-pane svg").forEach(function (c) {
      var b = c.getBoundingClientRect();
      if (c.tagName.toLowerCase() === "canvas") { ctx.drawImage(c, b.left - r.left, b.top - r.top + haut, b.width, b.height); }
    });
    var leg = (el._actives || []).map(function (l) { return l._lib; }).join(" · ");
    cartouche(ctx, cv.width, r.height + haut + 16, el._conf.titre, "Couches : " + leg + ". Source : " + (el._conf.source || "") + " Fond : Plan IGN.");
    telecharger(cv, (el._conf.titre || "carte").replace(/[^\wÀ-ÿ-]+/g, "_"));
  }
  function exporterGraphique(canvasGraphe) {
    var fig = canvasGraphe.closest(".infographie");
    var titre = fig ? (fig.querySelector("h3") || {}).textContent : "";
    var src = fig ? (fig.querySelector(".source-export") || {}).textContent : "";
    var haut = 32, bas = 50;
    var cv = document.createElement("canvas"); cv.width = canvasGraphe.width; cv.height = canvasGraphe.height + haut + bas;
    var ctx = cv.getContext("2d"); ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, cv.width, cv.height);
    ctx.drawImage(canvasGraphe, 0, haut);
    cartouche(ctx, cv.width, canvasGraphe.height + haut + 18, (titre || "").trim(), (src || "").trim());
    telecharger(cv, (titre || "graphique").trim().replace(/[^\wÀ-ÿ-]+/g, "_"));
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".carte-diag[data-conf]").forEach(initCarte);
    document.querySelectorAll("canvas[data-treemap]").forEach(initTreemap);
    document.addEventListener("click", function (ev) {
      var b = ev.target.closest("[data-export]");
      if (!b) { return; }
      var cible = document.getElementById(b.dataset.export);
      if (!cible) { return; }
      if (cible.classList.contains("carte-diag")) { exporterCarte(cible); } else { exporterGraphique(cible); }
    });
    var imp = document.getElementById("imprimer-onglet");
    if (imp) { imp.addEventListener("click", function () { window.print(); }); }
  });
  window.addEventListener("beforeprint", function () {
    document.querySelectorAll(".carte-diag").forEach(function (el) { if (el._carte) { el._carte.invalidateSize(); } });
  });
})();
