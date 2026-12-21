// Colonne du verdict : ce qu'un soignant doit savoir en 5 secondes, quatre mesures, puis les deux regards.
import { ArrowRight, Clock, Eye, Footprints, Gauge, ListChecks, PersonStanding, Timer } from "lucide-react";
import { useState } from "react";
import { principal } from "../analyse.js";
import { useDonnees } from "../donnees.jsx";
import { decideSeul, estOuverte, lieu, parUrgence, position, pourcent, score, secondes, troisReponses } from "../textes.js";
import { Carte } from "./ui.jsx";

const QUESTIONS = ["Que s'est-il passé ?", "Qu'est-ce que cela veut dire ?", "Que faire ?"];
const ABSENT = "non disponible";

/** `evenements` : ceux de cette analyse, relus toutes les 2 s, pour que « J'y vais » disparaisse dès qu'il est pris. */
function Reponses({ a, evenements }) {
  const { prendreEnCharge } = useDonnees();
  const [envoi, setEnvoi] = useState(false);
  const ouverte = evenements.filter(estOuverte).sort(parUrgence)[0];
  const prise = !ouverte && evenements.find((e) => e.alerte === "acquittee");
  const plan = evenements.map(position).find(Boolean);
  const jyVais = async () => { setEnvoi(true); await prendreEnCharge(ouverte); setEnvoi(false); };
  return (
    <Carte className="carte-sapin halo shrink-0 pile:order-first bas:!py-2.5" index={1}>
      <dl className="grid gap-2 vue:gap-1.5 bas:gap-1">
        {troisReponses(a, evenements).map((r, i) => (
          <div key={i}>
            <dt className="text-[0.86rem] text-brume bas:sr-only">{QUESTIONS[i]}</dt>
            <dd className={i ? "text-[1.05rem] leading-snug font-semibold" : "text-[1.6rem] leading-tight font-bold tracking-tight vue:text-[1.45rem]"}>{r}{i === 1 && plan && <span className="block text-[0.95rem] font-normal">D'après le plan : {plan}.</span>}</dd>
          </div>))}
      </dl>
      {ouverte && <button type="button" className="bouton mt-3 min-h-12 w-full text-[1.08rem] vue:mt-2.5 vue:min-h-11 bas:mt-2" aria-label={`J'y vais, ${lieu(ouverte)}`} onClick={jyVais} disabled={envoi}><Footprints className="size-5" aria-hidden />J'y vais</button>}
      {prise && <p className="mt-3 flex items-center gap-2 rounded-xl bg-sapin-2 px-3 py-2 font-semibold"><Footprints className="size-4.5 shrink-0" aria-hidden />Prise en charge{prise.ack_par && ` par ${prise.ack_par}`}</p>}
    </Carte>
  );
}

/** Petite carte colorée. `trait` : [début, fin] en % ; il situe la valeur, il n'annonce pas une tendance. */
function Mesure({ titre, icone: Icone, fond, valeur, suffixe, note, trait, repere }) {
  return (
    <li className={`flex min-w-0 flex-col rounded-2xl px-3.5 py-2.5 vue:px-3 vue:py-2 bas:py-1.5 ${fond}`}>
      <span className="flex items-center gap-1.5 text-[0.88rem] leading-tight font-semibold"><Icone className="size-4 shrink-0" aria-hidden />{titre}</span>
      <b className={`chiffres leading-tight ${valeur === null ? "my-1.5 text-[1.05rem] !tracking-normal" : "text-[1.8rem] bas:text-[1.5rem]"}`}>{valeur ?? ABSENT}{valeur !== null && suffixe && <span className="text-[0.95rem] tracking-normal">{suffixe}</span>}</b>
      <span className="text-[0.84rem] leading-tight">{note}</span>
      <span className="relative mt-auto block pt-1.5" aria-hidden><span className="block h-1 rounded-full bg-encre/10" />
        {trait && <span className="absolute bottom-0 h-1 rounded-full bg-sapin" style={{ left: `${trait[0]}%`, width: `${Math.max(2, trait[1] - trait[0])}%` }} />}
        {repere !== undefined && <span className="absolute -bottom-0.5 h-2 w-0.5 bg-encre" style={{ left: `${repere}%` }} />}</span>
    </li>
  );
}

export default function Verdict({ a, chrono, seuil, evenements }) {
  const e = principal(chrono.evenements);
  const p = chrono.courbe.length ? Math.max(...chrono.courbe.map((c) => c.probas.chute)) : null;
  const annule = e?.statut === "annule";
  const pc = (t) => Math.min(98, (t / chrono.duree_s) * 100);
  const seul = e && decideSeul(e);
  const impossible = !e && p === null;
  return (
    // page qui défile : les trois réponses passent avant la vidéo, le reste après
    <div className="min-w-0 pile:contents vue:grid vue:shrink-0 vue:grid-cols-[minmax(0,1.12fr)_minmax(0,1fr)] vue:gap-3">
      <Reponses a={a} evenements={evenements} />
      <ul className="grid grid-cols-2 gap-3 vue:gap-2.5" aria-label="Mesures principales">
        <Mesure titre={annule ? "Descente à" : "Chute à"} icone={Clock} fond={annule ? "bg-lavande-pale" : e ? "bg-corail-pale" : "bg-white"}
          valeur={e ? secondes(e.debut_s) : impossible ? null : "Aucune"} note={e ? "dans la vidéo" : impossible ? "analyse impossible" : "chute dans la vidéo"} trait={e && [pc(e.debut_s), pc(e.debut_s)]} />
        <Mesure titre="Score le plus haut" icone={Gauge} fond="bg-ambre" valeur={p === null ? null : score(p)} suffixe=" / 100" note={`seuil ${score(seuil)}`} trait={p === null ? null : [0, p * 100]} repere={seuil * 100} />
        <Mesure titre={annule ? "Vérification" : "Délai d'alerte"} icone={Timer} fond="bg-citron-pale" valeur={e ? secondes(e.t_alerte_s - e.debut_s) : impossible ? null : "Aucune"}
          note={e ? (annule ? "avant d'annuler" : "après la chute") : "alerte"} trait={e && [pc(e.debut_s), pc(e.t_alerte_s)]} />
        <Mesure titre="Corps visible" icone={PersonStanding} fond="bg-[#dcf1ff]" valeur={a.couverture_squelette == null ? null : pourcent(a.couverture_squelette)} note="des images" trait={a.couverture_squelette == null ? null : [0, a.couverture_squelette * 100]} />
      </ul>
      <Carte index={2} className="carte grid grid-cols-[minmax(0,1fr)_1.5rem_minmax(0,1fr)] items-center gap-1.5 !p-2.5 vue:col-span-2 vue:!p-2">
        <div className="flex h-full flex-col rounded-2xl bg-piste p-3 vue:px-3 vue:py-2 bas:flex-row bas:flex-wrap bas:content-center bas:items-baseline bas:gap-x-2 bas:py-1">
          <h2 className="flex items-center gap-1.5 text-[0.88rem] font-semibold"><Eye className="size-4 shrink-0" aria-hidden />1. Le modèle</h2>
          <p className="mt-1 leading-snug font-bold bas:mt-0">{impossible ? "N'a rien pu analyser" : seul || !e ? "N'a rien signalé" : "Ressemble à une chute"}</p>
          <p className="text-[0.86rem] text-gris bas:w-full">{impossible ? "score non disponible" : seul ? "Les règles ont décidé seules." : e ? `${score(e.confiance)} / 100 avant la décision` : `${score(p)} / 100 au plus haut`}</p>
          <p className="mt-auto pt-2 text-[0.86rem] leading-snug vue:hidden">Il cherche une chute dans 3 secondes de mouvement.</p>
        </div>
        <ArrowRight className="size-6" role="img" aria-label="puis" />
        <div className="flex h-full flex-col rounded-2xl bg-lavande-pale p-3 vue:px-3 vue:py-2 bas:flex-row bas:flex-wrap bas:content-center bas:items-baseline bas:gap-x-2 bas:py-1">
          <h2 className="flex items-center gap-1.5 text-[0.88rem] font-semibold"><ListChecks className="size-4 shrink-0" aria-hidden />2. Les règles</h2>
          <p className="mt-1 leading-snug font-bold bas:mt-0">{!e ? "Rien à vérifier" : annule ? "Alerte annulée" : seul ? "Alerte décidée" : "Alerte confirmée"}</p>
          <p className="text-[0.86rem] bas:w-full">{e ? `à ${secondes(e.t_alerte_s)} dans la vidéo` : impossible ? "aucune mesure" : "aucune descente suspecte"}</p>
          <p className="mt-auto pt-2 text-[0.86rem] leading-snug vue:hidden">Elles vérifient la posture avant d'alerter ou d'annuler.</p>
        </div>
      </Carte>
    </div>
  );
}
