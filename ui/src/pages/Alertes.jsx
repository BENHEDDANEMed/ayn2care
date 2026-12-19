// Ce qui attend une personne, puis ce qui attend une réponse, puis l'historique.
import { CircleCheck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { qualifier } from "../api.js";
import { Titre } from "../composants/Cadre.jsx";
import CarteAlerte from "../composants/CarteAlerte.jsx";
import Soignant from "../composants/Soignant.jsx";
import { Carte, EnTete, Panne, Segment } from "../composants/ui.jsx";
import { useDonnees } from "../donnees.jsx";
import { duree, estOuverte, heure, lieu, parUrgence, phrase, VERDICTS } from "../textes.js";

/** Retour du soignant : c'est lui qui alimente l'atlas des erreurs. */
function Constat({ e }) {
  const { actualiser, setMessage } = useDonnees();
  const [verdict, setVerdict] = useState(null);
  const [commentaire, setCommentaire] = useState("");
  const [erreur, setErreur] = useState(null);
  const enregistrer = async (ev) => {
    ev.preventDefault();
    if (!verdict) { setErreur("Choisissez un constat avant d'enregistrer."); return; }
    try {
      await qualifier(e.id, verdict, commentaire.trim());
      setMessage("Constat enregistré.");
      await actualiser();
    } catch (err) { setErreur(err.message); }
  };
  return (
    <Carte>
      <EnTete titre={`${lieu(e)} · que s'est-il passé ?`}
        sousTitre={`Prise en charge par ${e.ack_par} à ${heure(e.ack_le, true)}, ${duree(e.ack_le - e.alerte_le)} après l'alerte.`}
        droite={<Link to={`/analyses/${e.analyse_id}`} className="bouton bouton-clair">Voir la scène</Link>} />
      <p className="mt-1">{phrase(e.raison)}</p>
      <form onSubmit={enregistrer} className="mt-4 flex flex-wrap items-end gap-4">
        <Segment nom={`Constat pour ${lieu(e)}, alerte ${e.id}`} options={VERDICTS} valeur={verdict} onChange={(v) => { setVerdict(v); setErreur(null); }} />
        <label className="grid min-w-56 flex-1 gap-1 font-semibold">Commentaire (facultatif)<input className="champ font-normal" maxLength={500} value={commentaire} onChange={(x) => setCommentaire(x.target.value)} /></label>
        <button className="bouton">Enregistrer</button>
      </form>
      {erreur && <div className="mt-3"><Panne>{erreur}</Panne></div>}
    </Carte>
  );
}

export default function Alertes() {
  const { evenements } = useDonnees();
  const ev = [...(evenements ?? [])].reverse();
  const ouvertes = ev.filter(estOuverte).sort(parUrgence);
  const aCompleter = ev.filter((e) => e.alerte === "acquittee" && !e.verdict_soignant);
  const traitees = ev.filter((e) => e.alerte && e.verdict_soignant);
  return (
    <>
      <Titre titre="Alertes" sousTitre="À traiter, à compléter, puis traitées"><div className="w-80 max-w-full"><Soignant /></div></Titre>
      {!evenements ? <p className="text-gris">Chargement…</p> : ouvertes.length ? (
        <Carte className="carte-sapin grid gap-3">{ouvertes.map((e) => <CarteAlerte key={e.id} e={e} large />)}</Carte>
      ) : (
        <Carte className="carte flex items-center gap-4">
          <span className="tuile bg-citron"><CircleCheck className="size-5" aria-hidden /></span>
          <div><h2 className="font-bold">Aucune alerte ouverte</h2><p className="text-gris">Une nouvelle alerte apparaît ici et en haut de toutes les pages.</p></div>
        </Carte>
      )}
      {aCompleter.length > 0 && <h2 className="mt-3 text-xl font-bold tracking-tight">À compléter</h2>}
      {aCompleter.map((e) => <Constat key={e.id} e={e} />)}
      {traitees.length > 0 && (
        <>
          <h2 className="mt-3 text-xl font-bold tracking-tight">Traitées</h2>
          <Carte><ul className="-my-3 divide-y divide-ligne">
            {traitees.map((e) => (
              <li key={e.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div>
                  <p><b>{lieu(e)}</b> · {VERDICTS[e.verdict_soignant]}{e.commentaire && ` · « ${e.commentaire} »`}</p>
                  <p className="text-gris">Alerte à {heure(e.alerte_le, true)} · {phrase(e.raison)}</p>
                </div>
                <Link to={`/analyses/${e.analyse_id}`} className="bouton bouton-clair">Voir la scène</Link>
              </li>
            ))}
          </ul></Carte>
        </>
      )}
    </>
  );
}
