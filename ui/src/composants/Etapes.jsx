// Ce que chaque étape de l'analyse voit à l'instant affiché dans le lecteur : la chaîne complète, de l'image à la décision.
import { etape, mesureA } from "../lecture.js";
import { CLASSES, decimal, pourcent, score, secondes } from "../textes.js";
import { Carte, EnTete } from "./ui.jsx";

const FENETRE_S = 3; // durée lue par le modèle (WIN_S du contrat)
const oui = (v) => (v === null ? "inconnu" : v ? "oui" : "non");

function Etape({ n, titre, outil, valeur, children, pourquoi }) {
  return (
    <li className="flex min-w-0 flex-col gap-1.5 rounded-xl bg-fond p-4">
      <p className="flex items-center gap-2 font-bold"><span className="grid size-6 shrink-0 place-items-center rounded-full bg-sapin text-[0.8rem] text-white">{n}</span>{titre}</p>
      <p className="text-[0.86rem] text-gris">{outil}</p>
      {valeur && <p className="chiffres text-[1.25rem] leading-tight font-bold">{valeur}</p>}
      <div className="text-[0.92rem]">{children}</div>
      <p className="mt-auto border-t border-ligne pt-2 text-[0.88rem]"><b>Pourquoi ?</b> {pourquoi}</p>
    </li>
  );
}

const Mesure = ({ nom, valeur, regle }) => (
  <div className="flex flex-wrap justify-between gap-x-3 border-b border-ligne py-1 last:border-0"><dt>{nom}{regle && <span className="text-gris"> ({regle})</span>}</dt><dd className="font-bold tabular-nums">{valeur}</dd></div>
);

export default function Etapes({ donnees, chrono, seuil, t }) {
  const { vus, confiance, angle, descente, immobile } = mesureA(donnees, t);
  const { regles } = donnees.mesures;
  const f = chrono.courbe.filter((c) => c.t_dispo <= t + 1e-6).at(-1); // dernière fenêtre connue : rien du futur
  const scores = f && Object.entries(f.probas).sort((a, b) => b[1] - a[1]);
  const decision = etape(chrono, seuil, t);
  return (
    <Carte index={4} className="carte shrink-0">
      <EnTete titre="Comment le système a analysé cette scène" sousTitre="Les valeurs suivent le lecteur : déplacez le curseur pour voir chaque étape changer."
        droite={<p className="rounded-full bg-piste px-3.5 py-1.5 font-semibold tabular-nums">à {secondes(t)}</p>} />
      <ol className="mt-3 grid gap-3 md:pile:grid-cols-2 vue:grid-cols-3">
        <Etape n={1} titre="Trouver et suivre la personne" outil="YOLO26n-pose (pré-entraîné) + ByteTrack" valeur={vus ? "Personne visible" : "Personne non visible"}
          pourquoi="sans suivi, deux personnes dans la pièce mélangeraient leurs mouvements.">
          Le réseau cherche les personnes dans chaque image. ByteTrack donne à chacune un numéro et le garde d'une image à l'autre.
        </Etape>
        <Etape n={2} titre="Lire la posture" outil="17 points du corps par image" valeur={`${vus} points sur 17${vus ? ` · confiance ${pourcent(confiance)}` : ""}`}
          pourquoi="le modèle suivant voit un mouvement, pas un visage ni un décor.">
          Chaque point a une position (x, y) et une confiance. Sous {pourcent(0.3)}, le point est ignoré.
        </Etape>
        <Etape n={3} titre="Préparer 3 secondes de mouvement" outil="Fenêtre de 32 images, une nouvelle toutes les 0,5 s environ" valeur={f ? `De ${secondes(Math.max(0, f.t_dispo - FENETRE_S))} à ${secondes(f.t_dispo)}` : "Pas encore 3 secondes"}
          pourquoi="une personne loin ou près de la caméra donne ainsi des valeurs comparables.">
          Les points sont centrés sur le bassin, puis divisés par la longueur du tronc. Entrée du modèle : 32 images × 17 points × 3 valeurs.
        </Etape>
        <Etape n={4} titre="Reconnaître le mouvement" outil="GRU bidirectionnel, entraîné par nous (moyenne de 3 modèles)"
          pourquoi="une chute se reconnaît à l'enchaînement des positions, pas sur une seule image.">
          {scores ? (
            <ul className="grid gap-1" aria-label="Score de chaque mouvement sur 100">
              {scores.map(([c, p]) => (
                <li key={c} className="grid grid-cols-[minmax(0,1fr)_4.5rem_2rem] items-center gap-2"><span className={`truncate ${c === "chute" ? "font-bold" : ""}`}>{CLASSES[c] ?? c}</span>
                  <span className="h-2 overflow-hidden rounded-full bg-piste"><span className={`block h-full rounded-full ${c === "chute" ? "bg-corail" : "bg-sapin"}`} style={{ width: `${p * 100}%` }} /></span>
                  <span className="text-right tabular-nums">{score(p)}</span></li>))}
            </ul>) : "Le modèle attend sa première fenêtre complète."}
        </Etape>
        <Etape n={5} titre="Mesurer le corps" outil="Calcul géométrique, sans apprentissage"
          pourquoi="ces mesures se lisent et se vérifient ; elles servent à contrôler le modèle.">
          <dl>
            <Mesure nom="Inclinaison du tronc" regle="0° = droit" valeur={angle === null ? "inconnue" : `${Math.round(angle)}°`} />
            <Mesure nom="Descente du bassin" regle="en longueurs de tronc" valeur={descente === null ? "inconnue" : decimal(descente, 1)} />
            <Mesure nom="Immobile depuis 1 s" valeur={oui(immobile)} />
          </dl>
        </Etape>
        <Etape n={6} titre="Décider" outil={`Second regard : règles, après ${decimal(regles.confirmation_s, 1)} s d'observation`} valeur={decision.texte}
          pourquoi="annuler demande une preuve. Dans le doute, le système alerte.">
          <dl>
            <Mesure nom="Score de chute" regle={`alarme dès ${score(seuil)}`} valeur={f ? score(f.probas.chute) : "inconnu"} />
            <Mesure nom="Tronc droit" regle={`moins de ${regles.angle_droit}° : annule`} valeur={oui(angle === null ? null : angle < regles.angle_droit)} />
            <Mesure nom="Au sol" regle={`descente d'au moins ${decimal(regles.descente_sol, 1)}`} valeur={oui(descente === null ? null : descente >= regles.descente_sol)} />
          </dl>
        </Etape>
      </ol>
    </Carte>
  );
}
