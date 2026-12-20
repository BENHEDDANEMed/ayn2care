// Met en forme les données du Poste de nuit : indicateurs, frise par chambre, chambres, raisons.
// Fonctions pures (aucun affichage, aucun appel réseau), donc testables sans navigateur.
// Tout vient de l'API ; une donnée absente reste `null`, jamais un chiffre de remplacement.
import { court, estOuverte, etatEvenement } from "./textes.js";

export const PART_PASSEE = 80;   // le trait « maintenant » est toujours à 80 % de la frise
const LARGEUR_BLOC = 15;         // largeur minimale d'un bloc lisible, en % de la frise
export const FENETRES = { "1 h": 3600, "4 h": 4 * 3600, "12 h": 12 * 3600 };
const PAS = { 3600: 600, [4 * 3600]: 1800, [12 * 3600]: 7200 };
const GRAVITE = ["calme", "annule", "impossible", "acquittee", "en_attente", "escaladee"]; // du moins au plus urgent
const grave = (etat) => GRAVITE.indexOf(etat);

/** Trie « 4 » avant « 12 », puis les noms. */
const parChambre = (a, b) => a.localeCompare(b, "fr", { numeric: true });
const cumul = (n) => Array.from({ length: n }, (_, i) => i + 1);

/** `serie` = vraie évolution depuis la première alerte (pas de courbe s'il y a moins de 2 points). */
export function indicateurs(ev) {
  const alertes = ev.filter((e) => e.alerte);
  const prises = alertes.filter((e) => e.ack_le).sort((a, b) => a.ack_le - b.ack_le);
  const delais = prises.map((e) => e.ack_le - e.alerte_le);
  const constats = ev.filter((e) => e.verdict_soignant);
  const annulees = ev.filter((e) => e.statut === "annule").length;
  const fausses = constats.filter((e) => e.verdict_soignant === "fausse_alarme").length;
  let niveau = 0;
  const ouvertesDansLeTemps = [...alertes.map((e) => [e.alerte_le, 1]), ...prises.map((e) => [e.ack_le, -1])]
    .sort((a, b) => a[0] - b[0]).map(([, d]) => (niveau += d));
  return {
    ouvertes: alertes.filter(estOuverte).length,
    escaladees: alertes.filter((e) => e.alerte === "escaladee").length,
    alertes: alertes.length, ouvertesDansLeTemps,
    delaiMoyen: delais.length ? delais.reduce((a, b) => a + b, 0) / delais.length : null, delais,
    annulees, serieAnnulees: cumul(annulees), descentes: ev.length,
    fausses, serieFausses: cumul(fausses), constats: constats.length,
  };
}

/** Un élément par événement, plus un par analyse terminée sans aucune descente (« Calme » ou « Non analysée »).
    Heure réelle : celle de l'alerte, ou celle de l'envoi pour une descente annulée. */
export function elements(ev, analyses) {
  const envoi = Object.fromEntries(analyses.map((a) => [a.id, a.cree_le]));
  const avec = new Set(ev.map((e) => e.analyse_id));
  return [
    ...ev.map((e) => ({ t: e.alerte_le ?? envoi[e.analyse_id], chambre: e.chambre ?? "", etat: etatEvenement(e), texte: court(e.raison), analyse: e.analyse_id })),
    ...analyses.filter((a) => a.etat === "termine" && !avec.has(a.id))
      .map((a) => ({ t: a.cree_le, chambre: a.chambre ?? "", analyse: a.id,
        ...(a.verdict === "analyse_impossible" ? { etat: "impossible", texte: "Non analysée" } : { etat: "calme", texte: "Calme" }) })),
  ].filter((x) => x.t).sort((a, b) => a.t - b.t);
}

/** Un bloc finit à son heure réelle. Deux blocs qui se toucheraient dans la même chambre sont réunis :
    on garde l'état le plus urgent et on écrit combien il y en a, au lieu de décaler les heures. */
export function frise(el, maintenant, fenetre) {
  const debut = maintenant - (PART_PASSEE / 100) * fenetre;
  const pos = (t) => ((t - debut) / fenetre) * 100;
  const lignes = new Map();
  for (const x of el) {
    if (x.t < debut || x.t > maintenant + 1) continue;
    const fin = Math.min(pos(x.t), PART_PASSEE);
    const gauche = Math.max(0, fin - LARGEUR_BLOC);
    if (!lignes.has(x.chambre)) lignes.set(x.chambre, []);
    const blocs = lignes.get(x.chambre);
    const b = blocs.at(-1);
    if (b && gauche < b.droite + 0.4) {
      const garder = grave(x.etat) >= grave(b.etat) ? x : {};
      Object.assign(b, garder, { droite: fin, n: b.n + 1 });
    } else blocs.push({ ...x, gauche, droite: Math.max(fin, gauche + LARGEUR_BLOC), n: 1 });
  }
  // repères calés sur l'heure locale, sans passer sous l'étiquette « maintenant »
  const pas = PAS[fenetre];
  const decalage = -new Date(debut * 1000).getTimezoneOffset() * 60;
  const reperes = [];
  for (let t = (Math.floor((debut + decalage) / pas) + 1) * pas - decalage; t < debut + fenetre; t += pas)
    if (Math.abs(pos(t) - PART_PASSEE) > 7 && pos(t) < 97 && pos(t) > 3) reperes.push({ t, position: pos(t) });
  return { lignes: [...lignes].map(([chambre, blocs]) => ({ chambre, blocs })), reperes };
}

/** Les `n` chambres les plus urgentes, puis les plus récentes ; affichées dans l'ordre des numéros. */
export function chambresPrioritaires(lignes, n) {
  const rang = (l) => [Math.max(...l.blocs.map((b) => grave(b.etat))), l.blocs.at(-1).t];
  return [...lignes].sort((a, b) => rang(b)[0] - rang(a)[0] || rang(b)[1] - rang(a)[1]).slice(0, n)
    .sort((a, b) => parChambre(a.chambre, b.chambre));
}

/** État actuel de chaque chambre déjà vue : alerte ouverte, constat à compléter, non analysée (dernière analyse impossible), ou calme. */
export function chambres(el, ev) {
  const etats = Object.fromEntries(el.filter((x) => x.chambre).map((x) => [x.chambre, x.etat === "impossible" ? "impossible" : "calme"])); // trié par heure : la dernière analyse compte
  for (const e of ev) {
    if (!e.chambre) continue;
    if (estOuverte(e)) etats[e.chambre] = "alerte";
    else if (e.alerte === "acquittee" && !e.verdict_soignant && etats[e.chambre] !== "alerte") etats[e.chambre] = "constat";
  }
  return Object.entries(etats).map(([nom, etat]) => ({ nom, etat })).sort((a, b) => parChambre(a.nom, b.nom));
}

/** Nombre de descentes par raison, de la plus fréquente à la moins fréquente. */
export function parRaison(ev) {
  const n = new Map();
  for (const e of ev) {
    const cle = `${e.statut}|${court(e.raison)}`;
    n.set(cle, (n.get(cle) ?? 0) + 1);
  }
  return [...n].map(([cle, total]) => ({ nom: cle.split("|")[1], confirme: cle.startsWith("confirme"), total })).sort((a, b) => b.total - a.total);
}
