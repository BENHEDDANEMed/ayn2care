// La chaîne complète, de l'image à la décision, en un chemin. L'étape ouverte suit le lecteur ; un clic en ouvre une autre.
import { useEffect, useState } from "react";
import { etapeA, fenetreA } from "../analyse.js";
import { etape, mesureA } from "../lecture.js";
import { CLASSES, decimal, pourcent, score, secondes } from "../textes.js";

const FENETRE_S = 3; // durée lue par le modèle (WIN_S du contrat)
const oui = (v) => (v === null ? "non disponible" : v ? "oui" : "non");

const Mesure = ({ nom, valeur, regle }) => (
  <div className="flex flex-wrap justify-between gap-x-3 border-b border-ligne py-1 last:border-0"><dt>{nom}{regle && <span className="text-gris"> ({regle})</span>}</dt><dd className="font-bold tabular-nums">{valeur}</dd></div>
);

export default function Etapes({ donnees, chrono, seuil, t }) {
  const { vus, confiance, angle, descente, immobile } = mesureA(donnees, t);
  const { regles } = donnees.mesures;
  const f = fenetreA(chrono.courbe, t); // rien du futur
  const decision = etape(chrono, seuil, t);
  const active = etapeA({ vus, fenetre: f, etat: decision });
  const [choix, setChoix] = useState(null);
  useEffect(() => setChoix(null), [t]); // le lecteur bouge : on revient à l'étape en cours
  const ouverte = choix ?? active;
  const scores = f && Object.entries(f.probas).sort((a, b) => b[1] - a[1]).slice(0, 3);
  const etapes = [
    { titre: "Trouver la personne", outil: "YOLO26n-pose (pré-entraîné) + ByteTrack", valeur: vus ? "Personne visible" : "Personne non visible", pourquoi: "sans suivi, deux personnes dans la pièce mélangeraient leurs mouvements.",
      corps: "Le réseau cherche les personnes dans chaque image. ByteTrack donne à chacune un numéro et le garde d'une image à l'autre." },
    { titre: "Lire la posture", outil: "17 points du corps par image", valeur: `${vus} points sur 17${vus ? ` · confiance ${pourcent(confiance)}` : ""}`, pourquoi: "le modèle suivant voit un mouvement, pas un visage ni un décor.",
      corps: `Chaque point a une position (x, y) et une confiance. Sous ${pourcent(0.3)}, le point est ignoré.` },
    { titre: "Préparer 3 secondes", outil: "Fenêtre de 32 images, une nouvelle toutes les 0,5 s environ", valeur: f ? `De ${secondes(Math.max(0, f.t_dispo - FENETRE_S))} à ${secondes(f.t_dispo)}` : "Pas encore 3 secondes", pourquoi: "une personne loin ou près de la caméra donne ainsi des valeurs comparables.",
      corps: "Les points sont centrés sur le bassin, puis divisés par la longueur du tronc. Entrée du modèle : 32 images × 17 points × 3 valeurs." },
    { titre: "Reconnaître", outil: "GRU bidirectionnel, entraîné par nous (moyenne de 3 modèles)", valeur: f ? `Score de chute : ${score(f.probas.chute)} sur 100` : "En attente de 3 secondes", pourquoi: "une chute se reconnaît à l'enchaînement des positions, pas sur une seule image.",
      corps: scores ? <dl>{scores.map(([c, p]) => <Mesure key={c} nom={CLASSES[c] ?? c} valeur={score(p)} />)}</dl> : "Le modèle attend sa première fenêtre complète." },
    { titre: "Mesurer le corps", outil: "Calcul géométrique, sans apprentissage", valeur: angle === null ? "Mesure non disponible" : `Tronc à ${Math.round(angle)}°`, pourquoi: "ces mesures se lisent et se vérifient ; elles servent à contrôler le modèle.",
      corps: <dl><Mesure nom="Inclinaison du tronc" regle="0° = droit" valeur={angle === null ? "non disponible" : `${Math.round(angle)}°`} /><Mesure nom="Descente du bassin" regle="en longueurs de tronc" valeur={descente === null ? "non disponible" : decimal(descente, 1)} /><Mesure nom="Immobile depuis 1 s" valeur={oui(immobile)} /></dl> },
    { titre: "Décider", outil: `Règles, après ${decimal(regles.confirmation_s, 1)} s d'observation`, valeur: decision.texte, pourquoi: "annuler demande une preuve. Dans le doute, le système alerte.",
      corps: <dl><Mesure nom="Score de chute" regle={`à vérifier dès ${score(seuil)}`} valeur={f ? score(f.probas.chute) : "non disponible"} /><Mesure nom="Tronc droit" regle={`moins de ${regles.angle_droit}° : annule`} valeur={oui(angle === null ? null : angle < regles.angle_droit)} /><Mesure nom="Au sol" regle={`descente d'au moins ${decimal(regles.descente_sol, 1)}`} valeur={oui(descente === null ? null : descente >= regles.descente_sol)} /></dl> },
  ];
  const e = etapes[ouverte - 1];
  return (
    <>
      <ol className="grid grid-cols-6">
        {etapes.map((x, i) => {
          const n = i + 1;
          return (
            <li key={x.titre} className="relative">
              {i > 0 && <span className={`absolute top-[1.35rem] bas:top-[1.1rem] right-1/2 left-[-50%] h-[3px] ${n <= active ? "bg-sapin" : "bg-ligne"}`} aria-hidden />}
              <button type="button" onClick={() => setChoix(n)} aria-expanded={ouverte === n} aria-controls="etape-ouverte" aria-label={`Étape ${n} : ${x.titre}`}
                className="relative z-10 flex w-full flex-col items-center gap-1.5 rounded-xl px-1 py-1.5 text-center bas:gap-1 bas:py-1">
                <span className={`grid size-8 place-items-center rounded-full font-bold ring-4 bas:size-7 ring-white ${n === active ? "bg-citron outline-2 outline-sapin" : n < active ? "bg-sapin text-white" : "bg-ligne"}`}>{n}</span>
                <b className={`leading-tight max-sm:sr-only vue:text-[0.88rem] ${ouverte === n ? "underline decoration-2 underline-offset-4" : ""}`}>{x.titre}</b>
                {n === active && <span className="puce max-sm:sr-only vue:sr-only">en cours</span>}
              </button>
            </li>);
        })}
      </ol>
      <div id="etape-ouverte" className="mt-3 grid gap-x-8 gap-y-3 rounded-2xl bg-piste p-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)] vue:mt-1.5 vue:grid-cols-2 vue:gap-x-5 bas:leading-snug vue:p-3 vue:text-[0.92rem] bas:mt-1 bas:px-3 bas:py-2 bas:text-[0.88rem]">
        <div><p className="text-[0.88rem] text-gris">Étape {ouverte} · {e.titre}</p><p className="text-[1.35rem] leading-tight font-bold bas:text-[1.15rem] tracking-tight">{e.valeur}</p><p className="mt-1 text-[0.88rem] text-gris bas:sr-only">{e.outil}</p><p className="mt-3 vue:mt-1.5 bas:mt-1"><b>Pourquoi ?</b> {e.pourquoi}</p></div>
        <div className="self-center">{e.corps}</div>
      </div>
    </>
  );
}
