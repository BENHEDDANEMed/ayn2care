// Calculs du lecteur synchronisé (fonctions pures) et vidéo gardée pour la relecture.
import { court } from "./textes.js";

// Os dessinés entre les 17 points COCO : tête, bras, tronc, jambes
export const OS = [[0, 1], [0, 2], [1, 3], [2, 4], [3, 5], [4, 6], [5, 6], [5, 7], [7, 9], [6, 8], [8, 10], [5, 11], [6, 12], [11, 12], [11, 13], [13, 15], [12, 14], [14, 16]];
const CONFIANCE_MIN = 0.3; // MIN_CONF du contrat : en dessous, le point est considéré comme manquant

/** Points visibles à l'instant t ; `null` pour un point manquant, qui ne sera relié à rien. */
export function pose({ points, fps }, t) {
  return visibles(points[Math.min(points.length - 1, Math.max(0, Math.floor(t * fps + 1e-6)))] ?? []);
}
export const visibles = (image) => image.map(([x, y, c]) => (x === null || y === null || !(c >= CONFIANCE_MIN) ? null : [x, y]));

/** Mesures du serveur à l'instant t, avec le nombre de points visibles et leur confiance moyenne ; `null` si inconnu. */
export function mesureA({ points, fps, mesures }, t) {
  const i = Math.min(points.length - 1, Math.max(0, Math.floor(t * fps + 1e-6)));
  const c = points[i].filter((p) => p[0] !== null && p[2] >= CONFIANCE_MIN).map((p) => p[2]);
  return { vus: c.length, confiance: c.length ? c.reduce((a, b) => a + b, 0) / c.length : 0, angle: mesures.angle[i], descente: mesures.descente[i], immobile: mesures.immobile[i] };
}

/** Cadre autour des points visibles, un peu plus large que le corps : [x, y, largeur, hauteur]. `null` sous 4 points. */
export function boite(points) {
  const p = points.filter(Boolean);
  if (p.length < 4) return null;
  const [xs, ys] = [0, 1].map((k) => p.map((q) => q[k]));
  const [x, y, w, h] = [Math.min(...xs), Math.min(...ys), Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)];
  const m = Math.max(w, h) * 0.08;
  return [x - m, y - m, w + 2 * m, h + 2 * m];
}

/** Action la plus probable d'après la dernière fenêtre connue à l'instant t ; `null` avant la première. */
export function actionA(courbe, t) {
  const c = courbe.filter((f) => f.t_dispo <= t + 1e-6).at(-1);
  return c && t - c.t_dispo <= 1 ? Object.entries(c.probas).reduce((a, b) => (b[1] > a[1] ? b : a))[0] : null;
}

/** Cadre du dessin : la taille de la vidéo, sinon l'étendue des points. */
export function cadre({ size, points }) {
  if (size) return [0, 0, ...size];
  let [x0, y0, x1, y1] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const image of points) for (const [x, y] of image) {
    if (x === null || y === null) continue;
    x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
  }
  return x1 > x0 && y1 > y0 ? [x0 - 10, y0 - 10, x1 - x0 + 20, y1 - y0 + 20] : [0, 0, 320, 240];
}

/** Déplace un coin (ou toute la zone si `coin` est nul) sans jamais sortir de l'image. */
export function borner(polygone, coin, dx, dy, w, h) {
  const limite = (v, max) => Math.min(max, Math.max(0, v));
  if (coin !== null) return polygone.map(([x, y], i) => (i === coin ? [limite(x + dx, w), limite(y + dy, h)] : [x, y]));
  const [xs, ys] = [0, 1].map((k) => polygone.map((p) => p[k]));
  const [mx, my] = [Math.min(w - Math.max(...xs), Math.max(-Math.min(...xs), dx)), Math.min(h - Math.max(...ys), Math.max(-Math.min(...ys), dy))];
  return polygone.map(([x, y]) => [x + mx, y + my]);
}

/** Ce que le système savait à l'instant t. Une fenêtre centrée sur `t` n'est connue qu'à `t_dispo`, 1,5 s plus tard. */
export function etape({ courbe, evenements }, seuil, t) {
  if (!courbe.length && !evenements.length) return { texte: "Non analysé", etat: "suspect" };
  let e = { texte: "Rien à signaler", etat: "calme" };
  let avant = -1; // fin de l'événement précédent : ses fenêtres ne comptent pas pour le suivant
  for (const ev of [...evenements].sort((a, b) => a.t_alerte_s - b.t_alerte_s)) {
    const i = courbe.findIndex((c) => c.t_dispo > avant && c.t_dispo < ev.t_alerte_s && c.probas.chute >= seuil);
    if (i >= 0 && t >= courbe[i].t_dispo) e = { texte: "Descente suspecte", etat: "suspect" };
    if (i >= 0 && courbe[i + 1] && t >= courbe[i + 1].t_dispo) e = { texte: "Second regard : on vérifie", etat: "suspect" };
    if (t >= ev.t_alerte_s) e = { texte: `${court(ev.raison)} : ${ev.statut === "annule" ? "alerte annulée" : "alerte"}`, etat: ev.statut };
    avant = ev.t_alerte_s;
  }
  return e;
}

// La vidéo reste dans la mémoire de l'onglet, jamais écrite ailleurs : perdue si la page est rechargée. Une seule à la fois.
let gardee = { id: null, fichier: null };
export const garderVideo = (id, fichier) => { gardee = { id, fichier }; };
export const videoDe = (id) => (gardee.id === id ? gardee.fichier : null);
