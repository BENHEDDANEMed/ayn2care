// Analyse du mouvement : indicateurs, décision du système, mouvements reconnus et moments à revoir.
import { Activity, Armchair, ArrowDown, ArrowDownToLine, BedDouble, Eye, Hourglass, ListChecks, PersonStanding, ShoppingBasket, TrendingDown, TriangleAlert } from "lucide-react";
import { useMemo } from "react";
import { actions, bandes, bilan, moments } from "../mouvement.js";
import { CLASSES, court, decideSeul, decimal, phrase, position, pourcent, score, secondes } from "../textes.js";
import { Carte, EnTete, Kpi, Pastille } from "./ui.jsx";

const ICONES = { chute: TriangleAlert, au_sol_apres_chute: ArrowDownToLine, s_asseoir: Armchair, se_pencher_ramasser: ShoppingBasket, s_allonger_volontaire: BedDouble, autre: PersonStanding };

export function Indicateurs({ donnees }) {
  const b = useMemo(() => bilan(donnees), [donnees]);
  const { regles } = donnees.mesures;
  const a = (m) => (m ? `à ${secondes(m.t)}` : "squelette absent");
  return (
    <div className="grid shrink-0 grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-2 vue:grid-cols-4 vue:gap-3">
      <Kpi index={1} titre="Descente la plus rapide" icone={TrendingDown} tuile="bg-[#fde5dd] text-[#b83a1b]" valeur={b.vitesse && decimal(b.vitesse.valeur, 1)}
        puce="troncs / s" note={a(b.vitesse)} serie={b.series.vitesse} couleur="#e8623f" />
      <Kpi index={2} titre="Inclinaison maximale" icone={Activity} tuile="bg-lavande-pale text-[#6049d6]" valeur={b.angle && `${Math.round(b.angle.valeur)}°`}
        puce={`droit sous ${regles.angle_droit}°`} note={a(b.angle)} serie={b.series.angle} couleur="#7b68e0" />
      <Kpi index={3} titre="Descente du bassin" icone={ArrowDown} tuile="bg-[#eaf7ce] text-[#4c7a05]" valeur={b.descente && decimal(b.descente.valeur, 1)}
        puce={`au sol dès ${decimal(regles.descente_sol, 1)}`} note={a(b.descente)} serie={b.series.descente} couleur="#6e9e0b" />
      <Kpi index={4} titre="Temps sans bouger" icone={Hourglass} tuile="bg-[#2a5344] text-citron" valeur={b.immobile && secondes(b.immobile.valeur)} sombre
        puce={b.immobile ? pourcent(b.immobile.part) : "inconnu"} note="du temps mesuré" serie={[]} couleur="#c5f037" />
    </div>
  );
}

const arc = (de, a, r = 80) => {
  const p = (v) => [100 - r * Math.cos(Math.PI * v), 100 - r * Math.sin(Math.PI * v)].map((x) => x.toFixed(2)).join(" ");
  return `M ${p(de)} A ${r} ${r} 0 0 1 ${p(a)}`;
};
/** Demi-cercle : score le plus haut et seuil. Les deux valeurs sont aussi écrites. */
function Jauge({ valeur, seuil }) {
  return (
    <svg viewBox="0 0 200 118" className="mx-auto w-full max-w-56 shrink-0" role="img" aria-label={`Score le plus haut ${score(valeur)} sur 100, seuil ${score(seuil)}`}>
      <path d={arc(0, 1)} fill="none" stroke="var(--color-ligne)" strokeWidth="18" strokeLinecap="round" />
      {valeur > 0.005 && <path d={arc(0, Math.min(1, valeur))} fill="none" stroke={valeur >= seuil ? "var(--color-corail)" : "var(--color-sapin)"} strokeWidth="18" strokeLinecap="round" />}
      <path d={arc(seuil - 0.005, seuil + 0.005)} fill="none" stroke="var(--color-encre)" strokeWidth="28" />
      <text x="100" y="90" textAnchor="middle" className="chiffres" fontSize="42" fontWeight="700" fill="var(--color-encre)">{score(valeur)}</text>
      <text x="100" y="110" textAnchor="middle" fontSize="13" fill="var(--color-gris)">sur 100 · seuil {score(seuil)}</text>
    </svg>
  );
}

const Regard = ({ icone: Icone, titre, children }) => (
  <div className="border-t border-ligne pt-2.5">
    <h3 className="flex items-center gap-2 font-bold"><Icone className="size-4.5 shrink-0" aria-hidden />{titre}</h3>
    <div className="mt-1">{children}</div>
  </div>
);
/** L'idée du projet : le modèle s'inquiète, puis les règles vérifient. */
export function Decision({ chrono, seuil }) {
  const p = chrono.courbe.length ? Math.max(...chrono.courbe.map((c) => c.probas.chute)) : null;
  return (
    <Carte index={5} className="carte flex flex-col gap-2.5 vue:overflow-y-auto">
      <EnTete titre="Décision du système" sousTitre="Score de chute le plus haut" />
      {p !== null && <Jauge valeur={p} seuil={seuil} />}
      <Regard icone={Eye} titre="Premier regard : le modèle">
        {p === null ? "Vidéo trop courte ou personne trop peu visible : le modèle n'a rien pu analyser."
          : <>{p >= seuil ? "La descente ressemble à une chute." : "Le modèle n'a rien signalé."} <span className="text-gris">Ce score n'est pas une probabilité.</span></>}
      </Regard>
      <Regard icone={ListChecks} titre="Second regard : les règles">
        {!chrono.evenements.length && (p === null ? "Rien à vérifier : aucune mesure." : "Aucune descente à vérifier.")}
        {chrono.evenements.map((e) => (
          <div key={e.id} className="mt-2 first:mt-0">
            {/* ici c'est la décision qui compte ; le suivi de l'alerte est sur la page Alertes */}
            <Pastille etat={e.statut} />
            <p className="mt-1.5">{decideSeul(e) && <b>Décidé par le second regard. </b>}{phrase(e.raison)}</p>
            {position(e) && <p className="mt-1"><b>D'après le plan :</b> {position(e)}.</p>}
            <p className="text-gris">Décidé à {secondes(e.t_alerte_s)} dans la vidéo</p>
          </div>
        ))}
      </Regard>
    </Carte>
  );
}

/** Une ligne par mouvement : plus la case est foncée, plus le score est haut. Le trait suit le lecteur. */
export function Mouvements({ chrono, t, aller }) {
  const lignes = useMemo(() => actions(chrono.courbe), [chrono]);
  const cases = useMemo(() => bandes(chrono.courbe, chrono.duree_s), [chrono]);
  const viser = (ev) => { const r = ev.currentTarget.getBoundingClientRect(); aller(((ev.clientX - r.left) / r.width) * chrono.duree_s); };
  return (
    <Carte index={6} className="carte min-w-0">
      <EnTete titre="Mouvements reconnus par le modèle" sousTitre="Case foncée : score haut. Cliquez sur une ligne pour revoir ce moment."
        droite={lignes.length > 0 && <p className="self-end text-[0.86rem] text-gris">Score le plus haut</p>} />
      {!lignes.length && <p className="py-4 text-gris">Aucun mouvement analysé.</p>}
      <ul className="mt-3 grid gap-2">
        {lignes.map(({ classe, max }) => {
          const Icone = ICONES[classe] ?? PersonStanding;
          const chute = classe === "chute";
          return (
            <li key={classe} className="grid grid-cols-[minmax(0,1fr)_2rem] items-center gap-x-3 gap-y-1 sm:grid-cols-[15rem_minmax(0,1fr)_2rem]">
              <span className={`flex min-w-0 items-center gap-2.5 max-sm:col-span-2 ${chute ? "font-bold" : ""}`}>
                <span className={`tuile !size-8 ${chute ? "bg-corail-pale text-[#a5310f]" : "bg-piste"}`}><Icone className="size-4" aria-hidden /></span>
                <span className="truncate" title={CLASSES[classe] ?? classe}>{CLASSES[classe] ?? classe}</span></span>
              {/* souris seulement : au clavier, le curseur du lecteur et « Moments à revoir » font la même chose */}
              <span className="relative h-8 cursor-pointer overflow-hidden rounded-lg bg-piste" onClick={viser} aria-hidden>
                {cases.map((c, i) => <span key={i} title={`score ${score(c.probas[classe])}`} className={`absolute inset-y-0 ${chute ? "bg-corail" : "bg-sapin"}`} style={{ left: `${c.gauche}%`, width: `${c.largeur}%`, opacity: c.probas[classe] }} />)}
                <span className="absolute inset-y-0 w-0.5 bg-encre" style={{ left: `${Math.min(99.6, (t / chrono.duree_s) * 100)}%` }} />
              </span>
              <b className="text-right tabular-nums">{score(max)}</b>
            </li>
          );
        })}
      </ul>
      {lignes.length > 0 && <p className="mt-1.5 mr-11 flex justify-between text-[0.86rem] text-gris tabular-nums sm:ml-[15.75rem]" aria-hidden><span>0 s</span><span>{secondes(chrono.duree_s)}</span></p>}
    </Carte>
  );
}

const MOMENTS = {
  modele: [Eye, "bg-ambre", () => "Le modèle s'inquiète", (m) => `Score de chute ${score(m.score)} sur 100`],
  score: [Eye, "bg-piste", () => "Score de chute le plus haut", (m) => `${score(m.score)} sur 100, sans suite`],
  vitesse: [TrendingDown, "bg-[#fde5dd]", () => "Descente la plus rapide", (m) => `${decimal(m.valeur, 1)} ${m.valeur < 2 ? "longueur" : "longueurs"} de tronc par seconde`],
  angle: [Activity, "bg-lavande-pale", () => "Tronc le plus incliné", (m) => `${Math.round(m.valeur)}° par rapport à la verticale`],
  decision: [ListChecks, "bg-citron", (m) => (m.evenement.statut === "annule" ? "Alerte annulée" : "Alerte décidée"), (m) => court(m.evenement.raison)],
};
export function Moments({ chrono, seuil, donnees, t, aller }) {
  const l = useMemo(() => moments(chrono, seuil, donnees), [chrono, seuil, donnees]);
  return (
    <Carte index={7} className="carte min-w-0">
      <EnTete titre="Moments à revoir" sousTitre="Cliquez pour y aller dans la vidéo." />
      {!l.length && <p className="py-4 text-gris">Aucun moment mesuré.</p>}
      <ol className="mt-2 divide-y divide-ligne">
        {l.map((m, i) => {
          const [Icone, fond, titre, detail] = MOMENTS[m.type];
          return (
            <li key={i}>
              <button type="button" onClick={() => aller(m.t)} aria-current={Math.abs(t - m.t) < 0.1 || undefined}
                className="flex min-h-11 w-full items-center gap-3 rounded-xl px-1.5 py-1.5 text-left hover:bg-piste aria-[current]:bg-piste">
                <span className={`tuile !size-9 ${m.evenement?.statut === "annule" ? "bg-lavande" : fond}`}><Icone className="size-4" aria-hidden /></span>
                <span className="min-w-0 flex-1 leading-tight"><b className="block">{titre(m)}</b><span className="text-[0.88rem] text-gris">{detail(m)}</span></span>
                <span className="font-semibold tabular-nums">{secondes(m.t)}</span>
              </button>
            </li>
          );
        })}
      </ol>
      <p className="mt-2 text-[0.86rem] text-gris">Mesures faites sur le squelette : un point mal placé peut créer un pic.</p>
    </Carte>
  );
}
