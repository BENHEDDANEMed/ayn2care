// Écran d'accueil « Poste de nuit » : où en est la nuit, chambre par chambre, et que faut-il faire maintenant.
import { Bell, Eye, Flag, Timer, Video } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Titre } from "../composants/Cadre.jsx";
import CarteAlerte from "../composants/CarteAlerte.jsx";
import Soignant from "../composants/Soignant.jsx";
import { Avatar, Carte, ChiffreAnime, Courbe, EnTete, Pastille, places, Segment, useHauteur, useVueUnique } from "../composants/ui.jsx";
import { useDonnees, useMaintenant } from "../donnees.jsx";
import { chambres, chambresPrioritaires, elements, FENETRES, frise, indicateurs, PART_PASSEE, parRaison } from "../nuit.js";
import { court, duree, estOuverte, etatEvenement, heure, lieu, parUrgence, pluriel } from "../textes.js";

const BLOCS = {
  calme: ["Calme", "bg-ciel"], annule: ["Annulée", "bg-lavande"], impossible: ["Non analysée", "bg-ambre"], acquittee: ["Prise en charge", "bg-citron"],
  en_attente: ["Alerte", "bg-sapin text-white"], escaladee: ["Alerte", "bg-sapin text-white"],
};

function Kpi({ index, titre, icone: Icone, tuile, valeur, puce, note, serie, couleur, sombre }) {
  return (
    <Carte index={index} className={`${sombre ? "carte-sapin" : "carte"} flex flex-col gap-1.5`}>
      <div className="flex items-center justify-between gap-2">
        <h2 className={`truncate ${sombre ? "text-brume" : "text-gris"}`}>{titre}</h2>
        <span className={`tuile !size-8 ${tuile}`}><Icone className="size-4" aria-hidden /></span>
      </div>
      <div className="flex items-center gap-3">
        {valeur === null ? <p className="text-gris">pas encore disponible</p>
          : <p className="chiffres text-[2.3rem] vue:max-xl:text-[1.9rem] leading-none font-bold whitespace-nowrap">{typeof valeur === "number" ? <ChiffreAnime valeur={valeur} /> : valeur}</p>}
        <p className={`min-w-0 text-[0.84rem] leading-tight ${sombre ? "text-brume" : "text-gris"}`}><span className="puce mb-0.5 !py-0">{puce}</span><br />{note}</p>
        <div className="ml-auto max-sm:hidden vue:max-xl:hidden"><Courbe valeurs={serie} couleur={couleur} /></div>
      </div>
    </Carte>
  );
}

function Indicateurs({ ev }) {
  const k = useMemo(() => indicateurs(ev), [ev]);
  return (
    <div className="grid shrink-0 grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-2 vue:grid-cols-4 vue:gap-3">
      <Kpi index={0} titre="Alertes ouvertes" icone={Bell} tuile="bg-[#eaf7ce] text-[#4c7a05]" valeur={k.ouvertes}
        puce={pluriel(k.escaladees, "escaladée")} note={`sur ${pluriel(k.alertes, "alerte")}`} serie={k.ouvertesDansLeTemps} couleur="#6e9e0b" />
      <Kpi index={1} titre="Prise en charge" icone={Timer} tuile="bg-lavande-pale text-[#6049d6]" valeur={k.delaiMoyen === null ? null : duree(k.delaiMoyen)}
        puce={pluriel(k.delais.length, "alerte")} note="délai moyen" serie={k.delais} couleur="#7b68e0" />
      <Kpi index={2} titre="Descentes annulées" icone={Eye} tuile="bg-[#fde5dd] text-[#b83a1b]" valeur={k.annulees}
        puce="second regard" note={`sur ${pluriel(k.descentes, "descente")}`} serie={k.serieAnnulees} couleur="#e8623f" />
      <Kpi index={3} titre="Fausses alarmes" icone={Flag} tuile="bg-[#2a5344] text-citron" valeur={k.fausses} sombre
        puce={pluriel(k.constats, "constat")} note="par les soignants" serie={k.serieFausses} couleur="#c5f037" />
    </div>
  );
}

function Bloc({ b }) {
  return (
    <Link to={`/analyses/${b.analyse}`} title={`${b.texte}, ${heure(b.t)}. Voir la scène.`}
      className={`absolute inset-y-1.5 vue:inset-y-1 flex flex-col justify-center overflow-hidden rounded-xl px-2.5 leading-tight hover:brightness-95 ${BLOCS[b.etat][1]}`}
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
  const [zone, rem] = useHauteur();
  const visibles = chambresPrioritaires(lignes, places(rem === null ? null : rem - 2, 2.9, 8)); // 2 rem pour les heures
  const cachees = lignes.length - visibles.length;
  return (
    <Carte index={4} className="carte flex min-w-0 flex-col vue:min-h-0">
      <EnTete titre="La nuit, chambre par chambre" sousTitre={`Heures réelles, chambres fictives${cachees > 0 ? ` · ${visibles.length} sur ${lignes.length}` : ""}`}
        droite={<>
          <ul className="flex flex-wrap gap-x-4 gap-y-1 self-center text-[0.86rem] text-gris vue:max-xl:hidden">
            {["en_attente", "acquittee", "annule", "impossible", "calme"].map((k) => (
              <li key={k} className="flex items-center gap-1.5"><span className={`size-3 rounded ${BLOCS[k][1]}`} />{BLOCS[k][0]}</li>))}
          </ul>
          <Segment nom="Période affichée" options={Object.fromEntries(Object.keys(FENETRES).map((k) => [k, k]))} valeur={fenetre} onChange={setFenetre} />
        </>} />
      <div ref={zone} className="vue:min-h-0 vue:flex-1">
      {!visibles.length ? (
        <p className="py-10 text-gris">Aucune analyse sur cette période. <Link to="/analyser" className="font-semibold text-encre underline underline-offset-4">Analyser une vidéo</Link></p>
      ) : (
        <div className="relative mt-3 flex flex-col [--nom:3.4rem] sm:[--nom:10rem] vue:mt-0 vue:h-full">
          <div className="relative ml-(--nom) h-8 shrink-0 text-[0.86rem] text-gris" aria-hidden>
            {reperes.map((r, i) => <span key={r.t} className={`absolute top-1 -translate-x-1/2 ${i % 2 ? "max-sm:hidden" : ""}`} style={{ left: `${r.position}%` }}>{heure(r.t)}</span>)}
          </div>
          <ul className="flex flex-col gap-2 vue:min-h-0 vue:flex-1 vue:gap-1.5">
            {visibles.map(({ chambre, blocs }, rang) => (
              <li key={chambre} className="flex h-16 items-center vue:h-auto vue:max-h-18 vue:min-h-0 vue:flex-1">
                <div className="flex w-(--nom) shrink-0 items-center gap-2.5 pr-2 leading-tight">
                  <Avatar chambre={chambre} rang={rang} />
                  <div className="min-w-0 max-sm:sr-only">
                    <p className="truncate font-semibold">{chambre ? lieu({ chambre }) : "Non précisée"}</p>
                    <p className="text-[0.84rem] text-gris">{pluriel(blocs.reduce((n, b) => n + b.n, 0), "analyse")}</p>
                  </div>
                </div>
                <div className="relative h-full flex-1 rounded-xl bg-piste">
                  <span className="hachures absolute inset-y-0 right-0 rounded-r-xl" style={{ left: `${PART_PASSEE}%` }} />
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
      </div>
    </Carte>
  );
}

/** Le seul endroit qui demande une action. Les phrases entières si tout tient, sinon les cartes courtes. */
function ATraiter({ ev }) {
  const ouvertes = ev.filter(estOuverte).sort(parUrgence);
  const n = ouvertes.length;
  const [zone, rem] = useHauteur();
  const taille = ouvertes.some((e) => e.surface) ? 11 : 9.6; // une ligne de plus quand la position est connue
  const compacte = rem !== null && n * taille > rem;
  const visibles = ouvertes.slice(0, places(rem === null ? null : rem + 0.4, compacte ? 4.25 : taille, 3));
  return (
    <Carte index={5} className="carte-sapin halo flex flex-col gap-2.5 vue:min-h-0">
      <div className="flex items-center gap-3">
        <span className="flex items-center gap-2 rounded-full bg-sapin-2 px-3 py-1 text-[0.88rem] font-semibold"><span className={`size-2 rounded-full ${n ? "bg-corail" : "bg-citron"}`} />À traiter</span>
        <h2 className="text-xl font-bold tracking-tight">{n ? pluriel(n, "alerte") : "Aucune alerte"}</h2>
        {n > visibles.length && <Link to="/alertes" className="ml-auto rounded-full bg-[#101a14] px-3 py-1.5 text-[0.88rem] font-semibold">Tout voir</Link>}
      </div>
      <div ref={zone} className="flex flex-col gap-2 vue:min-h-0 vue:flex-1 vue:gap-1.5 vue:overflow-y-auto">
        {!n && <p className="text-brume">{ev.length ? `${pluriel(ev.length, "descente")} déjà ${ev.length > 1 ? "vérifiées" : "vérifiée"}.` : "Aucune descente vue pour l'instant."}</p>}
        {visibles.map((e) => <CarteAlerte key={e.id} e={e} compacte={compacte} />)}
      </div>
    </Carte>
  );
}

function Journal({ ev }) {
  const maintenant = useMaintenant();
  const n = ev.filter(estOuverte).length;
  const [zone, rem] = useHauteur();
  return (
    <Carte index={6} className="carte flex flex-col vue:min-h-0">
      <EnTete titre="Journal" sousTitre="Dernières descentes vérifiées" droite={n > 0 && <span className="puce puce-corail">{pluriel(n, "ouverte")}</span>} />
      {!ev.length && <p className="py-4 text-gris">Rien pour le moment.</p>}
      <ul ref={zone} className="mt-2 divide-y divide-ligne vue:mt-1 vue:min-h-0 vue:flex-1 vue:overflow-hidden">
        {[...ev].sort((a, b) => b.id - a.id).slice(0, places(rem, 2.9, 5)).map((e, i) => (
          <li key={e.id} className="flex items-center gap-3 py-2.5 vue:h-[2.9rem] vue:py-0">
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

const ETATS_CHAMBRE = { calme: ["Calme", "bg-sapin text-white"], constat: ["Constat", "bg-citron"], impossible: ["À vérifier", "bg-ambre"], alerte: ["Alerte", "bg-corail"] };
function Chambres({ el, ev }) {
  const liste = chambres(el, ev);
  const calmes = liste.filter((c) => c.etat === "calme").length;
  return (
    <Carte index={7} className="carte flex flex-col vue:min-h-0">
      <EnTete titre="Chambres" droite={liste.length > 0 && <p className="leading-none text-gris"><b className="text-[1.6rem] tracking-tight text-encre tabular-nums">{calmes}</b> sur {liste.length} {calmes > 1 ? "calmes" : "calme"}</p>} />
      {!liste.length && <p className="py-4 text-gris">Aucune chambre analysée.</p>}
      <ul className="mt-3 grid auto-rows-[minmax(2.35rem,4.5rem)] grid-cols-[repeat(auto-fill,minmax(4.8rem,1fr))] gap-1.5 vue:min-h-0 vue:flex-1 vue:overflow-y-auto">
        {liste.map(({ nom, etat }) => (
          <li key={nom} className={`flex min-w-0 flex-col justify-center rounded-xl px-2 leading-tight ${ETATS_CHAMBRE[etat][1]}`}>
            <b className="truncate">{nom}</b><span className="truncate text-[0.8rem]">{ETATS_CHAMBRE[etat][0]}</span>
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
    <Carte index={8} className="carte flex flex-col vue:min-h-0">
      <EnTete titre="Pourquoi le système a décidé" />
      <p className="flex flex-wrap gap-x-4 text-[0.86rem] text-gris"><span>Descentes par raison</span>
        <span className="flex items-center gap-1.5"><span className="size-3 rounded bg-sapin" />Alerte</span>
        <span className="flex items-center gap-1.5"><span className="size-3 rounded bg-lavande" />Annulée</span>
      </p>
      {!raisons.length && <p className="py-4 text-gris">Rien pour le moment.</p>}
      <ul className="mt-2 flex min-h-48 flex-1 gap-2.5 vue:mt-1 vue:min-h-0">
        {raisons.map((r) => (
          <li key={r.nom + r.confirme} className="flex max-w-24 min-w-0 flex-1 flex-col text-center text-[0.82rem] leading-tight">
            <b>{r.total}</b>
            <span className="relative my-1 flex-1 overflow-hidden rounded-xl bg-piste"><span className={`absolute inset-x-0 bottom-0 rounded-xl ${r.confirme ? "bg-sapin" : "bg-lavande"}`} style={{ height: `${(r.total / max) * 100}%` }} /></span>
            <span className="truncate" title={r.nom}>{r.nom}</span>
          </li>
        ))}
      </ul>
    </Carte>
  );
}

export default function Poste() {
  const { evenements: ev, analyses } = useDonnees();
  const el = useMemo(() => elements(ev ?? [], analyses), [ev, analyses]);
  const vue = useVueUnique();
  const h = new Date();
  const date = new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "long" }).format(h);
  return (
    <>
      <Titre onglet="Poste de nuit" titre={`${h.getHours() >= 18 || h.getHours() < 5 ? "Bonsoir" : "Bonjour"}, équipe de nuit`} sousTitre={`${date[0].toUpperCase()}${date.slice(1)} · AYN² Care`}>
        <Soignant />
        <Link to="/analyser" className="bouton"><Video className="size-4.5" aria-hidden />Analyser une vidéo</Link>
      </Titre>
      {!ev ? <p className="text-gris">Chargement…</p> : (
        <>
          {/* page qui défile : ce qui demande une action passe avant les chiffres */}
          {!vue && <ATraiter ev={ev} />}
          <Indicateurs ev={ev} />
          <div className="grid grid-cols-[minmax(0,1fr)] gap-4 vue:min-h-0 vue:flex-[3] vue:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] xl:vue:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] vue:grid-rows-[minmax(0,1fr)] vue:gap-3"><Frise el={el} />{vue && <ATraiter ev={ev} />}</div>
          <div className="grid grid-cols-[minmax(0,1fr)] gap-4 vue:min-h-0 vue:flex-[2] vue:grid-cols-[1.25fr_1fr_1.1fr] vue:grid-rows-[minmax(0,1fr)] vue:gap-3"><Journal ev={ev} /><Chambres el={el} ev={ev} /><Raisons ev={ev} /></div>
        </>
      )}
    </>
  );
}
