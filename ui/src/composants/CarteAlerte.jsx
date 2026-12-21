import { Eye } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useDonnees, useMaintenant } from "../donnees.jsx";
import { court, duree, heure, lieu, phrase, position, SURFACES } from "../textes.js";

/** Une alerte ouverte et ses deux actions. `large` : texte et boutons sur la même ligne (bandeau, page Alertes).
    `compacte` : deux lignes, pour montrer plusieurs alertes à la fois ; la phrase entière reste lue et au survol. */
export default function CarteAlerte({ e, large = false, compacte = false }) {
  const { delaiEscalade, prendreEnCharge } = useDonnees();
  const [envoi, setEnvoi] = useState(false);
  const depuis = useMaintenant() - e.alerte_le;
  const reste = delaiEscalade === null ? null : delaiEscalade - depuis;
  const suite = e.alerte === "escaladee" ? " · Escaladée (simulation)"
    : reste === null ? "" : reste > 0 ? ` · Escalade dans ${duree(Math.ceil(reste))}` : " · Escalade en cours";
  const plan = position(e);
  const ou = SURFACES[e.surface?.apres]?.[1];
  const jyVais = async () => { setEnvoi(true); await prendreEnCharge(e); setEnvoi(false); };
  if (compacte) {
    return (
      <div className="tache flex items-center gap-3 px-3 py-2" title={plan ? `${phrase(e.raison)} D'après le plan : ${plan}.` : phrase(e.raison)}>
        <div className="min-w-0 flex-1 leading-snug">
          <p className="relative truncate"><b>{lieu(e)}</b><span aria-hidden> · {court(e.raison)}{ou && ` · plan : ${ou}`}</span><span role="alert" className="sr-only">{lieu(e)}. {phrase(e.raison)}{plan && ` D'après le plan : ${plan}.`}</span></p>
          <p className="truncate text-[0.88rem] text-brume tabular-nums">{heure(e.alerte_le)} · Il y a {duree(depuis)}{suite}</p>
        </div>
        <button className="bouton !px-4" aria-label={`J'y vais, ${lieu(e)}`} onClick={jyVais} disabled={envoi}>J'y vais</button>
        <Link className="bouton bouton-fantome !px-3.5" to={`/analyses/${e.analyse_id}`} aria-label={`Voir la scène, ${lieu(e)}`} title="Voir la scène"><Eye className="size-4.5" aria-hidden /></Link>
      </div>
    );
  }
  return (
    <div className={`tache p-4 vue:px-4 vue:py-3 ${large ? "gap-4 md:flex md:items-center" : ""}`}>
      <div className="flex flex-1 items-start gap-3">
        <span className="tuile bg-corail text-lg font-extrabold text-encre" aria-hidden>!</span>
        <div className="leading-snug">
          {/* role=alert porte seulement le texte fixe : le compte à rebours ne doit pas être relu chaque seconde */}
          <p role="alert"><b>{lieu(e)}.</b> {phrase(e.raison)}</p>
          {plan && <p className="text-[0.92rem]">D'après le plan : {plan}.</p>}
          <p className="mt-0.5 text-[0.88rem] text-brume tabular-nums">{heure(e.alerte_le)} · Il y a {duree(depuis)}{suite}</p>
        </div>
      </div>
      <div className={`mt-3 flex gap-2 ${large ? "md:mt-0" : "md:pl-[3.15rem]"}`}>
        <button className="bouton max-md:min-h-14 max-md:flex-1 max-md:text-lg" aria-label={`J'y vais, ${lieu(e)}`} onClick={jyVais} disabled={envoi}>J'y vais</button>
        <Link className="bouton bouton-fantome max-md:min-h-14" to={`/analyses/${e.analyse_id}`} aria-label={`Voir la scène, ${lieu(e)}`}>Voir la scène</Link>
      </div>
    </div>
  );
}
