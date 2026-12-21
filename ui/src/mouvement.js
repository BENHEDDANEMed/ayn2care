// Analyse du mouvement sur toute la vidéo (fonctions pures), à partir des mesures du serveur. `null` = non mesurable, jamais un zéro.
const PAS_VITESSE_S = 0.5; // la vitesse est calculée sur une demi-seconde : moins sensible au tremblement des points

/** Plus grande valeur et son instant ; `null` si rien n'est mesuré. */
export function sommet(valeurs, fps) {
  let i = -1;
  valeurs.forEach((v, j) => { if (v !== null && (i < 0 || v > valeurs[i])) i = j; });
  return i < 0 ? null : { valeur: valeurs[i], t: i / fps };
}

/** Vitesse de descente du bassin à chaque image, en longueurs de tronc par seconde (positif = vers le bas). */
export function vitesses(descente, fps) {
  const pas = Math.max(1, Math.round(PAS_VITESSE_S * fps));
  return descente.map((d, i) => (i < pas || d === null || descente[i - pas] === null ? null : ((d - descente[i - pas]) * fps) / pas));
}

/** Les quatre indicateurs de la page, avec leur courbe. */
export function bilan({ fps, mesures }) {
  const vitesse = vitesses(mesures.descente, fps);
  const connus = mesures.immobile.filter((v) => v !== null).length;
  const immobiles = mesures.immobile.filter(Boolean).length;
  return {
    vitesse: sommet(vitesse, fps), angle: sommet(mesures.angle, fps), descente: sommet(mesures.descente, fps),
    immobile: connus ? { valeur: immobiles / fps, part: immobiles / connus } : null,
    series: { vitesse: reduire(vitesse), angle: reduire(mesures.angle), descente: reduire(mesures.descente) },
  };
}

/** Au plus `n` points pour une courbe miniature : le plus grand de chaque tranche, pour ne pas effacer un pic. */
export function reduire(valeurs, n = 40) {
  const v = valeurs.filter((x) => x !== null).map((x) => Math.max(0, x));
  const taille = Math.max(1, Math.ceil(v.length / n));
  return Array.from({ length: Math.ceil(v.length / taille) }, (_, i) => Math.max(...v.slice(i * taille, (i + 1) * taille)));
}

/** Score le plus haut de chaque mouvement, du plus fort au plus faible. */
export function actions(courbe) {
  if (!courbe.length) return [];
  return Object.keys(courbe[0].probas).map((classe) => ({ classe, max: Math.max(...courbe.map((c) => c.probas[classe])) })).sort((a, b) => b.max - a.max);
}

/** Bande de temps de chaque fenêtre, en % de la vidéo : jusqu'à mi-chemin de ses voisines. Un trou de mesure reste un trou. */
export function bandes(courbe, duree) {
  const ecarts = courbe.slice(1).map((c, i) => c.t - courbe[i].t).sort((a, b) => a - b);
  const demi = (ecarts[Math.floor(ecarts.length / 2)] ?? 0.5) / 2;
  return courbe.map((c, i) => {
    const debut = Math.max(0, c.t - Math.min(demi * 1.5, i ? (c.t - courbe[i - 1].t) / 2 : demi));
    const fin = Math.min(duree, c.t + Math.min(demi * 1.5, courbe[i + 1] ? (courbe[i + 1].t - c.t) / 2 : demi));
    return { gauche: (debut / duree) * 100, largeur: ((fin - debut) / duree) * 100, probas: c.probas };
  });
}

/** Moments à revoir, dans l'ordre : ce que le modèle, les mesures puis les règles ont vu. */
export function moments({ courbe, evenements }, seuil, donnees) {
  const l = [];
  let avant = -1;
  for (const e of [...evenements].sort((a, b) => a.t_alerte_s - b.t_alerte_s)) {
    const c = courbe.find((x) => x.t_dispo > avant && x.t_dispo < e.t_alerte_s && x.probas.chute >= seuil);
    if (c) l.push({ t: c.t_dispo, type: "modele", score: c.probas.chute });
    l.push({ t: e.t_alerte_s, type: "decision", evenement: e });
    avant = e.t_alerte_s;
  }
  if (!evenements.length && courbe.length) {
    const c = courbe.reduce((a, b) => (b.probas.chute > a.probas.chute ? b : a));
    l.push({ t: c.t_dispo, type: "score", score: c.probas.chute });
  }
  if (donnees?.mesures) {
    const { vitesse, angle } = bilan(donnees);
    if (vitesse?.valeur > 0) l.push({ t: vitesse.t, type: "vitesse", valeur: vitesse.valeur });
    if (angle) l.push({ t: angle.t, type: "angle", valeur: angle.valeur });
  }
  return l.sort((a, b) => a.t - b.t);
}
