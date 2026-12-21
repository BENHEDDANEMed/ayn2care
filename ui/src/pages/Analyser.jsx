// Envoi d'une vidéo, d'un squelette .npz ou d'un scénario préparé.
import { LoaderCircle, Lock, Search, Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { envoyer } from "../api.js";
import { Titre } from "../composants/Cadre.jsx";
import { Carte, Panne, Segment } from "../composants/ui.jsx";
import { useDonnees } from "../donnees.jsx";
import { garderVideo } from "../lecture.js";
import { FICHIER_VIDE } from "../textes.js";

const FORMATS = ".mp4,.avi,.mov,.mkv,.npz";
const TAILLE_MAX = 300 * 1024 * 1024; // même limite que l'API : on prévient avant un envoi inutile

export default function Analyser() {
  const naviguer = useNavigate();
  const { actualiser } = useDonnees();
  const [source, setSource] = useState("fichier");
  const [fichier, setFichier] = useState(null);
  const [scenarios, setScenarios] = useState(null); // null : pas encore lus ; [] : absents
  const [scenario, setScenario] = useState(null);
  const [chambre, setChambre] = useState("");
  const [titre, setTitre] = useState("");
  const [envoi, setEnvoi] = useState(false);
  const [erreur, setErreur] = useState(null);

  useEffect(() => {
    fetch("/demo/scenarios.json").then((r) => r.json()).then((s) => { setScenarios(s); setScenario(s[0]); }).catch(() => setScenarios([]));
  }, []);

  const choisir = (f) => {
    setErreur(null);
    if (!f) return;
    if (!FORMATS.split(",").some((x) => f.name.toLowerCase().endsWith(x))) setErreur("Format refusé. Choisissez une vidéo .mp4, .avi, .mov, .mkv ou un squelette .npz.");
    else if (!f.size) setErreur(FICHIER_VIDE);
    else if (f.size > TAILLE_MAX) setErreur("Fichier trop gros : 300 Mo au plus.");
    else setFichier(f);
  };

  const soumettre = async (e) => {
    e.preventDefault();
    setEnvoi(true);
    setErreur(null);
    try {
      const demo = source === "scenario";
      const contenu = demo ? await (await fetch(`/demo/${scenario.cle}.npz`)).blob() : fichier;
      const id = await envoyer(contenu, demo ? `${scenario.cle}.npz` : fichier.name, chambre.trim(), titre.trim() || (demo ? scenario.nom : ""));
      if (!demo && !fichier.name.toLowerCase().endsWith(".npz")) garderVideo(id, fichier);
      actualiser();
      naviguer(`/analyses/${id}`);
    } catch (err) {
      setErreur(err.message);
      setEnvoi(false);
    }
  };
  const pret = source === "fichier" ? fichier : scenario;

  return (
    <>
      <Titre titre="Analyser une vidéo" sousTitre="Le modèle regarde la descente, puis les règles vérifient comment elle se termine." />
      <Carte>
        <form className="grid gap-5 vue:gap-4" onSubmit={soumettre}>
          <div><Segment nom="Que voulez-vous analyser ?" options={{ fichier: "Mon fichier", scenario: scenarios?.[0]?.reel ? "Un cas réel" : "Un scénario préparé" }} valeur={source} onChange={(v) => { setSource(v); setErreur(null); }} /></div>
          {source === "fichier" ? (
            <div>
              <label onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); choisir(e.dataTransfer.files[0]); }}
                className="flex min-h-44 vue:min-h-40 cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-[#cfd4c5] bg-piste p-6 text-center focus-within:border-encre hover:border-sapin-3">
                <input type="file" accept={FORMATS} className="sr-only" onChange={(e) => choisir(e.target.files[0])} />
                <span className="tuile bg-citron"><Upload className="size-5" aria-hidden /></span>
                <b>{fichier ? fichier.name : "Choisir un fichier ou le déposer ici"}</b>
                <span className="text-gris">{fichier ? "Cliquez pour en choisir un autre" : "MP4, AVI, MOV, MKV ou squelette NPZ · 300 Mo au plus"}</span>
              </label>
              <p className="mt-3 flex items-start gap-2 text-gris"><Lock className="mt-1 size-4 shrink-0" aria-hidden />La vidéo est effacée dès que le squelette est extrait. Seuls les 17 points du corps sont gardés.</p>
            </div>
          ) : (
            <fieldset>
              <legend className="mb-3 text-gris">{scenarios?.[0]?.reel ? "Vraies personnes filmées (Le2i, UR Fall), sans l'image. Le modèle les a vues à l'entraînement : elles montrent son fonctionnement, pas sa performance." : "Squelettes synthétiques : mouvements dessinés par calcul, sans personne filmée."}</legend>
              {scenarios?.length === 0 && <Panne>Scénarios absents. Lancez <code>python ui/demo/scenarios.py</code>, puis rechargez la page.</Panne>}
              <div className="grid gap-3 sm:grid-cols-2 vue:grid-cols-5">
                {scenarios?.map((s) => (
                  <label key={s.cle} className={`cursor-pointer rounded-2xl p-4 has-focus-visible:outline-3 has-focus-visible:outline-offset-2 has-focus-visible:outline-encre ${scenario?.cle === s.cle ? "bg-sapin text-white" : "bg-piste hover:bg-[#e4e8da]"}`}>
                    <input type="radio" name="scenario" className="sr-only" checked={scenario?.cle === s.cle} onChange={() => setScenario(s)} />
                    <b className="block">{s.nom}</b><span className={scenario?.cle === s.cle ? "text-brume" : "text-gris"}>{s.montre}</span>
                  </label>
                ))}
              </div>
            </fieldset>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="grid gap-1.5 font-semibold">Chambre<input className="champ font-normal" maxLength={80} placeholder="12" value={chambre} onChange={(e) => setChambre(e.target.value)} /></label>
            <label className="grid gap-1.5 font-semibold">Titre (facultatif)<input className="champ font-normal" maxLength={80} placeholder={source === "scenario" ? scenario?.nom : "Assise rapide, essai 1"} value={titre} onChange={(e) => setTitre(e.target.value)} /></label>
          </div>
          {erreur && <Panne>{erreur}</Panne>}
          <button className="bouton justify-self-start" disabled={!pret || envoi}>
            {envoi ? <LoaderCircle className="size-4.5 animate-spin" aria-hidden /> : <Search className="size-4.5" aria-hidden />}{envoi ? "Envoi du fichier…" : "Analyser"}
          </button>
        </form>
      </Carte>
    </>
  );
}
