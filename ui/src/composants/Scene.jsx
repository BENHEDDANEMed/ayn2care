// Ce que le modèle voit, dessiné sur la vraie image : squelette en couleurs, cadre de la personne et état en toutes lettres.
import { boite, OS } from "../lecture.js";

export const ETATS = {
  calme: ["Rien à signaler", "#98d6fd"], descente: ["Descente rapide", "#fce3a6"], verification: ["Chute possible", "#fce3a6"], suspect: ["Chute possible", "#fce3a6"],
  alerte: ["Chute", "#f7785a"], confirme: ["Chute", "#f7785a"], annule: ["Pas une chute", "#b6a8fc"],
};
// une couleur par partie du corps : on suit chaque membre même quand la personne est au sol
const couleur = ([a, b]) => (b <= 4 ? "#ffffff" : a >= 11 && b >= 13 ? "#ff9d5c" : a >= 5 && b <= 10 && !(a === 5 && b === 6) ? "#c5f037" : "#4cc3ff");

/** `points` : 17 points [x, y] ou null. `largeur` : taille du dessin, pour garder traits et lettres lisibles.
    `cadre` : faux sur la page d'analyse, où l'action est écrite dans un coin de la vidéo. */
export function Personne({ points, largeur, etat, texte, cadre = true }) {
  const u = largeur / 100;
  const b = cadre ? boite(points) : null;
  const teinte = ETATS[etat][1];
  const etiquette = texte ?? ETATS[etat][0];
  const [lt, ht] = [etiquette.length * u * 1.75 + u * 2, u * 4.6];
  return (
    <g>
      {b && <rect x={b[0]} y={b[1]} width={b[2]} height={b[3]} rx={u} fill={teinte} fillOpacity={etat === "calme" ? 0 : 0.12} stroke={teinte} strokeWidth={u * 0.6} />}
      {OS.map((os) => points[os[0]] && points[os[1]] && (
        <line key={os.join("-")} x1={points[os[0]][0]} y1={points[os[0]][1]} x2={points[os[1]][0]} y2={points[os[1]][1]} stroke={couleur(os)} strokeWidth={u * 0.8} strokeLinecap="round" />))}
      {points.map((p, i) => p && <circle key={i} cx={p[0]} cy={p[1]} r={u * 0.75} fill="#fff" stroke="#0b2540" strokeWidth={u * 0.25} />)}
      {b && (
        <g transform={`translate(${Math.max(0, Math.min(largeur - lt, b[0]))} ${b[1] >= ht ? b[1] - ht : b[1]})`}>
          <rect width={lt} height={ht} rx={u} fill={teinte} />
          <text x={u} y={ht * 0.7} fontSize={u * 3.1} fontWeight="700" fill="#14201a">{etiquette}</text>
        </g>)}
    </g>
  );
}
