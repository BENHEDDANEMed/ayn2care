// Zones d'une chambre dessinées sur l'image de la caméra. Le mot est toujours écrit : la couleur ne suffit pas.
import { SURFACES } from "../textes.js";

export const TEINTES = { lit: "#b6a8fc", canape: "#98d6fd", chaise: "#fce3a6", fauteuil_roulant: "#f7785a", sol: "#c5f037" };
/** Le sol d'abord : les meubles se dessinent par-dessus, comme dans le calcul. */
export const parProfondeur = (surfaces) => surfaces.map((s, i) => ({ ...s, i })).sort((a, b) => (b.classe === "sol") - (a.classe === "sol"));

export function Zone({ s, unite, ...reste }) {
  const [x, y] = [0, 1].map((k) => Math.min(...s.polygone.map((p) => p[k])));
  return (
    <g {...reste}>
      <polygon points={s.polygone.map((p) => p.join(",")).join(" ")} fill={TEINTES[s.classe]} fillOpacity={s.classe === "sol" ? 0.16 : 0.34} stroke={TEINTES[s.classe]} strokeWidth={unite * 0.6} strokeLinejoin="round" />
      <text x={x + unite * 1.5} y={y + unite * 5} fontSize={unite * 4} fontWeight="700" fill="#fff" stroke="#0d392a" strokeWidth={unite} paintOrder="stroke" style={{ userSelect: "none" }}>{SURFACES[s.classe][0]}</text>
    </g>
  );
}
