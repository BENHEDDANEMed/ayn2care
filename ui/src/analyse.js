// Page d'analyse (fonctions pures) : repères de la frise, événement affiché, règles du second regard, étape en cours.
// Rien n'est recalculé : les instants, scores et raisons viennent de l'API. `null` = non disponible, jamais un zéro.
import { decimal } from "./textes.js";

const EPS = 1e-6;

/** Première fenêtre au-dessus du seuil avant une décision : l'instant où le modèle a vraiment su (`t_dispo`). */
function signal(courbe, seuil, avant, decision) {
  return courbe.find((c) => c.t_dispo > avant && c.t_dispo < decision && c.probas.chute >= seuil) ?? null;
}

/** Repères de la frise, dans l'ordre de la vidéo. `connu` : instant à partir duquel le système le savait. */
export function reperes({ courbe, evenements }, seuil) {
  const l = [];
  let avant = -1;
  for (const e of [...evenements].sort((a, b) => a.t_alerte_s - b.t_alerte_s)) {
    const annule = e.statut === "annule";
    const s = signal(courbe, seuil, avant, e.t_alerte_s);
    l.push({ t: e.debut_s, connu: e.t_alerte_s, type: annule ? "descente" : "chute", texte: annule ? "Descente" : "Chute", id: e.id });
    if (s) l.push({ t: s.t_dispo, connu: s.t_dispo, type: "suspecte", texte: "Descente suspecte", id: e.id });
    l.push({ t: e.t_alerte_s, connu: e.t_alerte_s, type: annule ? "annulee" : "alerte", texte: annule ? "Alerte annulée" : "Alerte décidée", id: e.id });
    avant = e.t_alerte_s;
  }
  return l.sort((a, b) => a.t - b.t);
}

/** Moment clé précédent et suivant ; `null` s'il n'y en a pas. */
export function voisins(l, t) {
  const ts = l.map((r) => r.t);
  return { avant: ts.filter((x) => x < t - 0.05).at(-1) ?? null, apres: ts.find((x) => x > t + 0.05) ?? null };
}

/** Place les étiquettes sur autant de lignes qu'il faut pour qu'aucune n'en recouvre une autre. `rem` : taille du texte de la page, en pixels. */
export function placer(l, duree, largeur, rem = 16) {
  const fins = []; // fin de la dernière étiquette de chaque ligne
  return l.map((r) => {
    const w = (r.texte.length + 7) * rem * 0.47 + rem * 0.5; // 7 caractères pour l'heure
    const x = Math.max(0, Math.min(largeur - w, (r.t / duree) * largeur));
    let ligne = fins.findIndex((f) => f <= x);
    if (ligne < 0) ligne = fins.length;
    fins[ligne] = x + w;
    return { ...r, x, ligne };
  });
}

/** Dernière fenêtre connue à l'instant t ; `null` avant la première. Rien du futur. */
export const fenetreA = (courbe, t) => courbe.filter((c) => c.t_dispo <= t + EPS).at(-1) ?? null;

/** Événements dans l'ordre des décisions. Deux décisions au même instant (deux personnes) : la chute confirmée passe en dernier, c'est elle qui reste affichée. */
export const ordonner = (evenements) => [...evenements].sort((a, b) => a.t_alerte_s - b.t_alerte_s || (a.statut === "confirme") - (b.statut === "confirme"));

/** Celui qui explique la vidéo : la première chute confirmée, sinon la dernière descente annulée. */
export const principal = (evenements) => evenements.find((e) => e.statut === "confirme") ?? evenements.at(-1) ?? null;

/** L'événement que le lecteur vient de passer, sinon le premier à venir. */
export function evenementA(evenements, t) {
  const l = ordonner(evenements);
  return l.filter((e) => e.t_alerte_s <= t + EPS).at(-1) ?? l[0] ?? null;
}

const PERDU = ["squelette perdu après une descente", "squelette perdu pendant l'alarme"];
/** Les règles du second regard dans l'ordre de `decider.py`. Celle qui tranche est lue dans `raison`, pas devinée.
    `reponse` : true, false, ou null si la règle n'a pas été utile. `m` : mesures à l'instant de la décision. */
export function regles(e, m, r) {
  if (e.raison === "glissade lente : au sol et immobile")
    return [{ question: "La personne reste-t-elle au sol, sans bouger ?", mesure: "Le modèle n'avait rien signalé", reponse: true, effet: "Une glissade lente est aussi une alerte.", tranche: true }];
  const seul = !e.confiance;
  const rang = PERDU.includes(e.raison) ? 0 : e.statut === "annule" ? 1 : e.raison.startsWith("au sol") ? 2 : 3;
  const mes = (v, texte) => (v === null || v === undefined ? "mesure non disponible" : texte(v));
  const l = [
    { question: "La personne est-elle encore visible ?", mesure: mes(m && m.vus, (v) => `${v} points du corps sur 17`), oui: "On peut mesurer le corps.",
      non: seul ? "Elle a disparu après une descente : on alerte." : "Impossible de vérifier : on alerte.", bon: rang > 0 },
    { question: "Le tronc est-il redressé ?", mesure: mes(m?.angle, (v) => `${Math.round(v)}° mesurés${r ? `, droit sous ${r.angle_droit}°` : ""}`), oui: "Une personne droite n'est pas au sol : on annule.", non: "Rien ne permet d'annuler.", bon: rang === 1 },
    { question: "Le bassin est-il descendu au sol ?", mesure: mes(m?.descente, (v) => `${decimal(v, 1)} mesuré${r ? `, au sol dès ${decimal(r.descente_sol, 1)}` : ""}`), oui: "La personne est au sol : on alerte.", non: "La hauteur reste incertaine.", bon: rang === 2 },
    { question: "Dans le doute, faut-il alerter ?", mesure: "Annuler demande une preuve", oui: "Rien ne prouve que tout va bien : on alerte.", bon: true },
  ];
  return l.map(({ question, mesure, oui, non, bon }, i) => (i > rang ? { question, mesure: "", reponse: null, effet: "Pas nécessaire : la décision est déjà prise.", tranche: false }
    : { question, mesure, reponse: bon, effet: bon ? oui : non, tranche: i === rang }));
}

/** Étape de l'analyse (1 à 6) où en est le système à l'instant t. `texte` : état donné par `etape` du lecteur. */
export function etapeA({ vus, fenetre, etat }) {
  if (etat.etat === "confirme" || etat.etat === "annule") return 6;
  if (!vus) return 1;
  if (!fenetre) return 3;
  return etat.texte === "Second regard : on vérifie" ? 5 : 4;
}
