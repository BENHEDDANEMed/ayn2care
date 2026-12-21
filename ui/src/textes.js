// Traduit ce que l'API renvoie en phrases simples (B7). Aucun calcul de verdict ici : seulement des mots.
// Pourquoi : un soignant doit comprendre une alerte en 3 secondes, sans probabilité ni vocabulaire technique.

export const BANDEAU_DEMO = "Moteur de démonstration : règle simple, sans apprentissage. Ces résultats ne mesurent pas notre modèle.";

// raison écrite par src/decision/decider.py -> [phrase pour le soignant, version très courte pour les blocs et les barres]
export const RAISONS = {
  "au sol, immobile": ["La personne est au sol et ne bouge plus.", "Au sol"],
  "au sol, ne se relève pas": ["La personne est au sol et ne s'est pas relevée.", "Au sol"],
  "glissade lente : au sol et immobile": ["La personne a glissé lentement et reste au sol.", "Glissade"],
  "squelette perdu après une descente": ["La personne est descendue, puis n'est plus visible. À vérifier.", "Non visible"],
  "squelette perdu pendant l'alarme": ["Mouvement brusque, puis la personne n'est plus visible. À vérifier.", "Non visible"],
  "ne se redresse pas, hauteur incertaine": ["Descente brusque, la personne ne se redresse pas. À vérifier.", "Allongée"],
  "la personne s'est relevée": ["La personne s'est relevée. Pas d'alerte.", "Relevée"],
  "descente faible (assise ou penchée)": ["La personne s'est assise ou penchée. Pas d'alerte.", "Assise"],
  "clip trop court ou personne trop peu visible": ["Le clip est trop court, ou la personne n'est pas assez visible.", "Non analysée"],
  "aucune descente suspecte": ["Aucune descente suspecte n'a été vue.", "Calme"],
};
const PREFIXE_ANNULEE = "alerte du modèle annulée : ";
const sansPrefixe = (r) => (r.startsWith(PREFIXE_ANNULEE) ? r.slice(PREFIXE_ANNULEE.length) : r);
// raisons d'une ancienne règle B2, encore présentes dans les bases déjà remplies
const ANCIENNES = { "allongée en hauteur moyenne, premier regard très sûr": ["Descente brusque, la personne est allongée. À vérifier.", "Allongée"] };
const mots = (r) => RAISONS[sansPrefixe(r)] ?? ANCIENNES[sansPrefixe(r)];

/** Raison inconnue : on montre le texte brut plutôt que de le cacher. */
export const phrase = (r) => mots(r)?.[0] ?? sansPrefixe(r);
export const court = (r) => mots(r)?.[1] ?? sansPrefixe(r);

export const CLASSES = {
  chute: "Chute", au_sol_apres_chute: "Au sol après une chute", s_asseoir: "S'asseoir",
  se_pencher_ramasser: "Se pencher, ramasser", s_allonger_volontaire: "S'allonger volontairement", autre: "Autre",
};
export const VERDICTS = { vraie_chute: "Vraie chute", fausse_alarme: "Fausse alarme", autre: "Autre" };

// classe d'une zone (src/decision/surface.py) -> [nom, où est la personne]
export const SURFACES = { lit: ["Lit", "sur le lit"], canape: ["Canapé", "sur le canapé"], chaise: ["Chaise", "sur la chaise"],
  fauteuil_roulant: ["Fauteuil roulant", "dans le fauteuil roulant"], sol: ["Sol", "au sol"] };

/** Où est la personne d'après les zones dessinées. `null` : aucune zone pour cette chambre. Ne contredit pas l'alerte, la précise. */
export function position(e) {
  if (!e.surface) return null;
  const { avant, apres, posture_apres: posture } = e.surface;
  if (!SURFACES[apres]) return "position incertaine";
  const ou = SURFACES[apres][1];
  const venait = avant !== apres && SURFACES[avant] ? `, avant : ${SURFACES[avant][1]}` : "";
  return `${posture === "couchee" ? `allongée ${ou}` : `redressée, pieds ${ou}`}${venait}`;
}

/** La chambre telle que saisie ; « 12 » devient « Chambre 12 ». */
export const lieu = (e) => (!e.chambre ? "Chambre non précisée" : /^\d/.test(e.chambre) ? `Chambre ${e.chambre}` : e.chambre);
export const etatEvenement = (e) => (e.statut === "annule" ? "annule" : e.alerte);
export const estOuverte = (e) => e.alerte === "en_attente" || e.alerte === "escaladee";
/** Les alertes escaladées d'abord, puis la plus ancienne. */
export const parUrgence = (a, b) => (b.alerte === "escaladee") - (a.alerte === "escaladee") || a.alerte_le - b.alerte_le;
/** confiance = 0 : le modèle n'avait rien signalé, les règles du second regard ont décidé. */
export const decideSeul = (e) => !e.confiance;
export const pluriel = (n, mot) => `${n} ${mot}${n > 1 ? "s" : ""}`;

// --- nombres et durées à la française ---
export const decimal = (x, d = 2) => new Intl.NumberFormat("fr-FR", { maximumFractionDigits: d }).format(x);
export const secondes = (s) => `${new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(s)} s`; // instant DANS la vidéo
export const pourcent = (p) => `${Math.round(p * 100)} %`;
/** Sortie du modèle, sans « % » : ce n'est pas une probabilité (docs/ANALYSES_COMPLEMENTAIRES.md). */
export const score = (p) => String(Math.round(p * 100));
/** Durée RÉELLE, temps écoulé depuis une alerte. */
export function duree(s) {
  s = Math.max(0, Math.trunc(s));
  const deux = (n) => String(n).padStart(2, "0");
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.trunc(s / 60)} min ${deux(s % 60)} s`;
  return `${Math.trunc(s / 3600)} h ${deux(Math.trunc((s % 3600) / 60))} min`;
}
export const heure = (t, avecSecondes = false) =>
  new Date(t * 1000).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", ...(avecSecondes && { second: "2-digit" }) });

// --- les trois questions du cours : que s'est-il passé, qu'est-ce que cela veut dire, que faire ---
export function troisReponses(analyse, evenements) {
  if (analyse.verdict === "chute") {
    const n = evenements.filter((e) => e.statut === "confirme").length;
    const ou = lieu(analyse);
    return [
      `Chute détectée à ${secondes(analyse.debut_s)}${n > 1 ? ` (${n} événements)` : ""}`,
      phrase(analyse.explication[0]),
      !analyse.chambre ? "Allez voir la personne." : ou.startsWith("Chambre") ? `Allez voir la c${ou.slice(1)}.` : `Allez voir : ${ou}.`,
    ];
  }
  if (analyse.verdict === "analyse_impossible")
    return ["Analyse impossible", `${phrase(analyse.explication[0])} Une chute reste possible.`, "Vérifiez sur place, puis envoyez une vidéo plus longue."];
  return [evenements.length ? "Descente vérifiée, pas de chute" : "Pas de chute",
    [...new Set(analyse.explication.map(phrase))].join(" "), "Rien à faire."];
}

export const FICHIER_VIDE = "Ce fichier est vide (0 octet) : l'enregistrement ou la copie n'a pas abouti. Copiez à nouveau la vidéo.";

/** Message d'échec de l'API -> [ce qui se passe, quoi faire]. */
export const erreurAnalyse = (message) => ((message ?? "").includes("module manquant")
  ? ["Ce poste n'a pas encore le module qui lit les vidéos.",
    "Envoyez un squelette .npz ou utilisez un scénario préparé. Pour les vidéos, installez ultralytics et imageio."]
  : ["L'analyse n'a pas pu aller au bout.", "Vérifiez que le fichier est lisible, puis renvoyez-le."]);
