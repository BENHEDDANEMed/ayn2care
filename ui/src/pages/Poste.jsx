// Écran d'accueil « Poste de nuit » : où en est la nuit, chambre par chambre, et que faut-il faire maintenant.
import { Bell, Eye, Flag, Timer, Video } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Titre } from "../composants/Cadre.jsx";
import CarteAlerte from "../composants/CarteAlerte.jsx";
import Soignant from "../composants/Soignant.jsx";
import { Avatar, Carte, ChiffreAnime, Courbe, EnTete, Pastille, Segment } from "../composants/ui.jsx";
import { useDonnees, useMaintenant } from "../donnees.jsx";
import { chambres, chambresPrioritaires, elements, FENETRES, frise, indicateurs, PART_PASSEE, parRaison } from "../nuit.js";
import { court, duree, estOuverte, etatEvenement, heure, lieu, parUrgence, pluriel } from "../textes.js";

const BLOCS = {
  calme: ["Calme", "bg-ciel"], annule: ["Annulée", "bg-lavande"], acquittee: ["Prise en charge", "bg-citron"],
  en_attente: ["Alerte", "bg-sapin text-white"], escaladee: ["Alerte", "bg-sapin text-white"],
};
const LIGNES_VISIBLES = 8;

function Kpi({ index, titre, icone: Icone, tuile, valeur, puce, note, serie, couleur, sombre }) {
  return (
    <Carte index={index} className={`${sombre ? "carte-sapin" : "carte"} flex flex-col gap-2`}>
      <div className="flex items-center justify-between gap-2">
        <h2 className={sombre ? "text-brume" : "text-gris"}>{titre}</h2>
        <span className={`tuile ${tuile}`}><Icone className="size-4.5" aria-hidden /></span>
      </div>
      <div className="flex items-end justify-between gap-2">
        <div>
          {valeur === null ? <p className="py-2 text-gris">pas encore disponible</p>
            : <p className="chiffres text-[2.5rem] leading-none font-bold">{typeof valeur === "number" ? <ChiffreAnime valeur={valeur} /> : valeur}</p>}
          <p className={`mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[0.86rem] ${sombre ? "text-brume" : "text-gris"}`}><span className="puce">{puce}</span>{note}</p>
        </div>
        <Courbe valeurs={serie} couleur={couleur} />
      </div>
    </Carte>
  );
}

function Indicateurs({ ev }) {
  const k = useMemo(() => indicateurs(ev), [ev]);
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <Kpi index={0} titre="Alertes ouvertes" icone={Bell} tuile="bg-[#eaf7ce] text-[#4c7a05]" valeur={k.ouvertes}
        puce={pluriel(k.escaladees, "escaladée")} note={`sur ${pluriel(k.alertes, "alerte")}`} serie={k.ouvertesDansLeTemps} couleur="#6e9e0b" />
      <Kpi index={1} titre="Prise en charge" icone={Timer} tuile="bg-lavande-pale text-[#6049d6]" valeur={k.delaiMoyen === null ? null : duree(k.delaiMoyen)}
        puce={pluriel(k.delais.length, "alerte")} note="délai moyen" serie={k.delais} couleur="#7b68e0" />
      <Kpi index={2} titre="Descentes annulées" icone={Eye} tuile="bg-[#fde5dd] text-[#b83a1b]" valeur={k.annulees}
        puce="second regard" note={`sur ${pluriel(k.descentes, "descente")}`} serie={k.serieAnnulees} couleur="#e8623f" />
      <Kpi index={3} titre="Fausses alarmes signalées" icone={Flag} tuile="bg-[#2a5344] text-citron" valeur={k.fausses} sombre
        puce={pluriel(k.constats, "constat")} note="par les soignants" serie={k.serieFausses} couleur="#c5f037" />
    </div>
  );
}

function Bloc({ b }) {
  return (
    <Link to={`/analyses/${b.analyse}`} title={`${b.texte}, ${heure(b.t)}. Voir la scène.`}
      className={`absolute inset-y-1.5 flex flex-col justify-center overflow-hidden rounded-xl px-2.5 leading-tight hover:brightness-95 ${BLOCS[b.etat][1]}`}
      style={{ left: `${b.gauche}%`, width: `${b.droite - b.gauche}%` }}>
      {estOuverte({ alerte: b.etat }) && <span className="absolute top-1.5 right-1.5 size-2 rounded-full bg-corail" />}
      <b className="truncate text-[0.88rem] max-sm:sr-only">{b.n > 1 ? `${b.texte} (${b.n})` : b.texte}</b>
      <span className="truncate text-[0.82rem] max-sm:sr-only">{heure(b.t)}</span>
    </Link>
  );
}

function Frise({ el }) {
  const maintenant = useMaintenant();
  const [fenetre, setFenetre] = useState("1 h");
  const { lignes, reperes } = frise(el, maintenant, FENETRES[fenetre]);
  const visibles = chambresPrioritaires(lignes, LIGNES_VISIBLES);
  const cachees = lignes.length - visibles.length;
  return (
    <Carte index={4} className="carte min-w-0 xl:col-span-2">
      <EnTete titre="La nuit, chambre par chambre" sousTitre="Heures réelles, chambres fictives"
        droite={<>
          <ul className="flex flex-wrap gap-x-4 gap-y-1 self-center text-[0.86rem] text-gris">
            {["en_attente", "acquittee", "annule", "calme"].map((k) => (
              <li key={k} className="flex items-center gap-1.5"><span className={`size-3 rounded ${BLOCS[k][1]}`} />{BLOCS[k][0]}</li>))}
          </ul>
          <Segment nom="Période affichée" options={Object.fromEntries(Object.keys(FENETRES).map((k) => [k, k]))} valeur={fenetre} onChange={setFenetre} />
        </>} />
      {!visibles.length ? (
        <p className="py-10 text-gris">Aucune analyse sur cette période. <Link to="/analyser" className="font-semibold text-encre underline underline-offset-4">Analyser une vidéo</Link></p>
      ) : (
        <div className="relative mt-3 [--nom:3.4rem] sm:[--nom:10.5rem]">
          <div className="relative ml-(--nom) h-8 text-[0.86rem] text-gris" aria-hidden>
            {reperes.map((r, i) => <span key={r.t} className={`absolute top-1 -translate-x-1/2 ${i % 2 ? "max-sm:hidden" : ""}`} style={{ left: `${r.position}%` }}>{heure(r.t)}</span>)}
          </div>
          <ul className="grid gap-2">
            {visibles.map(({ chambre, blocs }, rang) => (
              <li key={chambre} className="flex items-center">
                <div className="flex w-(--nom) shrink-0 items-center gap-2.5 pr-2 leading-tight">
                  <Avatar chambre={chambre} rang={rang} />
                  <div className="min-w-0 max-sm:sr-only">
                    <p className="truncate font-semibold">{chambre ? lieu({ chambre }) : "Non précisée"}</p>
                    <p className="text-[0.84rem] text-gris">{pluriel(blocs.reduce((n, b) => n + b.n, 0), "analyse")}</p>
                  </div>
                </div>
                <div className="relative h-16 flex-1 rounded-2xl bg-piste">
                  <span className="hachures absolute inset-y-0 right-0 rounded-r-2xl" style={{ left: `${PART_PASSEE}%` }} />
                  {blocs.map((b) => <Bloc key={b.analyse + b.t} b={b} />)}
                </div>
              </li>
            ))}
          </ul>
          <div className="pointer-events-none absolute inset-y-0 right-0 left-(--nom)" aria-hidden>
            <div className="absolute inset-y-0 w-0.5 -translate-x-1/2 bg-corail" style={{ left: `${PART_PASSEE}%` }} />
            <span className="absolute top-0 -translate-x-1/2 rounded-full bg-corail px-2.5 py-0.5 text-[0.86rem] font-bold" style={{ left: `${PART_PASSEE}%` }}>{heure(maintenant)}</span>
          </div>
        </div>
      )}
      {cachees > 0 && <p className="mt-3 text-gris">{cachees > 1 ? `${cachees} autres chambres sont` : "Une autre chambre est"} dans la carte « Chambres ».</p>}
    </Carte>
  );
}

/** Le seul endroit qui demande une action. */
function ATraiter({ ev }) {
  const ouvertes = ev.filter(estOuverte).sort(parUrgence);
  const n = ouvertes.length;
  return (
    <Carte index={5} className="carte-sapin halo flex flex-col gap-3">
      <p className="flex items-center gap-2 self-start rounded-full bg-sapin-2 px-3.5 py-1.5 text-[0.88rem] font-semibold">
        <span className={`size-2 rounded-full ${n ? "bg-corail" : "bg-citron"}`} />À traiter
      </p>
      <h2 className="max-w-[12em] text-2xl leading-tight font-bold tracking-tight">{n ? `${pluriel(n, "alerte")} à traiter maintenant` : "Aucune alerte"}</h2>
      {!n && <p className="text-brume">{ev.length ? `${pluriel(ev.length, "descente")} déjà ${ev.length > 1 ? "vérifiées" : "vérifiée"}.` : "Aucune descente vue pour l'instant."}</p>}
      {ouvertes.slice(0, 3).map((e) => <CarteAlerte key={e.id} e={e} />)}
      {n > 3 && <Link to="/alertes" className="bouton bouton-fantome self-start">{n > 4 ? `Voir les ${n - 3} autres` : "Voir la dernière"}</Link>}
      <div className="mt-auto pt-1"><Soignant /></div>
    </Carte>
  );
}

function Journal({ ev }) {
  const maintenant = useMaintenant();
  const n = ev.filter(estOuverte).length;
  return (
    <Carte index={6}>
      <EnTete titre="Journal" sousTitre="Dernières descentes vérifiées" droite={n > 0 && <span className="puce puce-corail">{pluriel(n, "ouverte")}</span>} />
      {!ev.length && <p className="py-4 text-gris">Rien pour le moment.</p>}
      <ul className="mt-2 divide-y divide-ligne">
        {[...ev].sort((a, b) => b.id - a.id).slice(0, 5).map((e, i) => (
          <li key={e.id} className="flex items-center gap-3 py-2.5">
            <Avatar chambre={e.chambre} rang={i} />
            <div className="min-w-0 flex-1 leading-tight"><p className="truncate font-semibold">{lieu(e)}</p><p className="text-[0.88rem] text-gris">{court(e.raison)}</p></div>
            <Pastille etat={etatEvenement(e)} />
            <span className="w-[5.2rem] text-right text-[0.88rem] font-semibold tabular-nums max-sm:hidden">{e.alerte_le ? duree(maintenant - e.alerte_le) : ""}</span>
          </li>
        ))}
      </ul>
    </Carte>
  );
}

const ETATS_CHAMBRE = { calme: ["Calme", "bg-sapin text-white"], constat: ["À compléter", "bg-citron"], alerte: ["Alerte", "bg-corail"] };
function Chambres({ el, ev }) {
  const liste = chambres(el, ev);
  const calmes = liste.filter((c) => c.etat === "calme").length;
  return (
    <Carte index={7}>
      <EnTete titre="Chambres" />
      {liste.length ? <p className="text-[2.2rem] leading-tight font-bold tabular-nums">{calmes}<span className="ml-1.5 text-base font-medium text-gris">sur {liste.length} {calmes > 1 ? "calmes" : "calme"}</span></p>
        : <p className="py-4 text-gris">Aucune chambre analysée.</p>}
      <ul className="mt-3 grid grid-cols-[repeat(auto-fill,minmax(5.6rem,1fr))] gap-2">
        {liste.map(({ nom, etat }) => (
          <li key={nom} className={`flex min-h-16 flex-col justify-between rounded-xl px-3 py-2 ${ETATS_CHAMBRE[etat][1]}`}>
            <b className="truncate">{nom}</b><span className="text-[0.8rem]">{ETATS_CHAMBRE[etat][0]}</span>
          </li>
        ))}
      </ul>
    </Carte>
  );
}

function Raisons({ ev }) {
  const raisons = parRaison(ev).slice(0, 6);
  const max = raisons[0]?.total ?? 1;
  return (
    <Carte index={8} className="carte flex flex-col">
      <EnTete titre="Pourquoi le système a décidé" sousTitre="Nombre de descentes par raison" />
      <p className="mt-1.5 flex gap-4 text-[0.86rem] text-gris">
        <span className="flex items-center gap-1.5"><span className="size-3 rounded bg-sapin" />Alerte</span>
        <span className="flex items-center gap-1.5"><span className="size-3 rounded bg-lavande" />Annulée</span>
      </p>
      {!raisons.length && <p className="py-4 text-gris">Rien pour le moment.</p>}
      <ul className="mt-2 flex min-h-48 flex-1 gap-2.5">
        {raisons.map((r) => (
          <li key={r.nom + r.confirme} className="flex max-w-24 min-w-0 flex-1 flex-col text-center text-[0.82rem]">
            <b>{r.total}</b>
            <span className="relative my-1 flex-1 overflow-hidden rounded-xl bg-piste"><span className={`absolute inset-x-0 bottom-0 rounded-xl ${r.confirme ? "bg-sapin" : "bg-lavande"}`} style={{ height: `${(r.total / max) * 100}%` }} /></span>
            <span className="h-9 leading-tight">{r.nom}</span>
          </li>
        ))}
      </ul>
    </Carte>
  );
}

export default function Poste() {
  const { evenements: ev, analyses } = useDonnees();
  const el = useMemo(() => elements(ev ?? [], analyses), [ev, analyses]);
  const h = new Date();
  const date = new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "long" }).format(h);
  return (
    <>
      <Titre titre={`${h.getHours() >= 18 || h.getHours() < 5 ? "Bonsoir" : "Bonjour"}, équipe de nuit`} sousTitre={`${date[0].toUpperCase()}${date.slice(1)} · AYN² Care`}>
        <Link to="/analyser" className="bouton"><Video className="size-4.5" aria-hidden />Analyser une vidéo</Link>
      </Titre>
      {!ev ? <p className="text-gris">Chargement…</p> : (
        <>
          <Indicateurs ev={ev} />
          <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-3"><Frise el={el} /><ATraiter ev={ev} /></div>
          <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-[1.35fr_1fr_1.1fr]"><Journal ev={ev} /><Chambres el={el} ev={ev} /><Raisons ev={ev} /></div>
        </>
      )}
    </>
  );
}
