// Appels à l'API FastAPI (B5) via /api : l'adresse réelle vient de API_URL (Vite ou nginx).
// L'interface ne connaît que ces routes : aucun accès à la base ni au modèle.
const BASE = "/api";

export class ErreurAPI extends Error {
  constructor(message, { code = null, injoignable = false } = {}) {
    super(message);
    this.code = code;
    this.injoignable = injoignable;
  }
}

// Clé d'accès (AYN2_CLE côté API) : gardée pour l'onglet seulement, jamais écrite dans le code ni dans l'image Docker.
export const definirCle = (cle) => sessionStorage.setItem("cle", cle.trim());

async function appeler(chemin, options = {}, delai = 8000) {
  const controle = new AbortController();
  const minuteur = setTimeout(() => controle.abort(), delai);
  try {
    const cle = sessionStorage.getItem("cle");
    const entetes = cle ? { ...options.headers, "X-Cle-API": cle } : options.headers;
    const reponse = await fetch(BASE + chemin, { ...options, headers: entetes, signal: controle.signal });
    const json = await reponse.json().catch(() => null);
    if (!reponse.ok) {
      // Pas de JSON : la réponse vient du relais (Vite, nginx), donc l'API elle-même est arrêtée.
      if (!json && reponse.status >= 500) throw new ErreurAPI("L'API ne répond pas. Vérifiez qu'elle est lancée.", { injoignable: true });
      const d = json?.detail;
      throw new ErreurAPI(Array.isArray(d) ? d.map((x) => x.msg).join(" ; ") : d || `Erreur ${reponse.status}`, { code: reponse.status });
    }
    return json;
  } catch (e) {
    if (e.name === "AbortError") throw new ErreurAPI("L'API ne répond pas (délai dépassé).", { injoignable: true });
    if (e instanceof TypeError) throw new ErreurAPI("L'API ne répond pas. Vérifiez qu'elle est lancée.", { injoignable: true });
    throw e;
  } finally {
    clearTimeout(minuteur);
  }
}

/** Même appel, mais la réponse est un fichier. */
async function telecharger(chemin, options) {
  const cle = sessionStorage.getItem("cle");
  const r = await fetch(BASE + chemin, { ...options, headers: cle ? { "X-Cle-API": cle } : {} }).catch(() => null);
  if (!r) throw new ErreurAPI("L'API ne répond pas.", { injoignable: true });
  if (!r.ok) throw new ErreurAPI((await r.json().catch(() => null))?.detail ?? `Erreur ${r.status}`, { code: r.status });
  return r.blob();
}

const enJson = (corps) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corps) });

export const sante = () => appeler("/health", {}, 4000);
export const reglages = () => appeler("/v1/settings");
export const analyses = () => appeler("/v1/analyses");
export const analyse = (id) => appeler(`/v1/analyses/${id}`);
export const chronologie = (id) => appeler(`/v1/analyses/${id}/timeline`);
export const squelette = (id) => appeler(`/v1/analyses/${id}/squelette`, {}, 30000);
export const evenements = () => appeler("/v1/events");
export const accuser = (id, par) => appeler(`/v1/events/${id}/ack`, enJson({ par }));
export const qualifier = (id, verdict, commentaire) =>
  appeler(`/v1/events/${id}/feedback`, enJson({ verdict, commentaire: commentaire || null }));

export const zones = (chambre) => appeler(`/v1/zones?chambre=${encodeURIComponent(chambre)}`);
export const dessinerZones = (chambre, corps) => appeler(`/v1/zones?chambre=${encodeURIComponent(chambre)}`, { ...enJson(corps), method: "PUT" });

// --- direct : une image, une réponse, puis l'image suivante. Aucune file d'attente, donc aucun retard qui s'accumule. ---
export const ouvrirDirect = (options) => appeler("/v1/direct", enJson(options), 120000); // premier lancement : chargement du modèle de pose
export const imageDirect = (id, t, image) => appeler(`/v1/direct/${id}/image?t=${t.toFixed(4)}`, { method: "POST", headers: { "Content-Type": "image/jpeg" }, body: image }, 10000);
export const fermerDirect = (id) => appeler(`/v1/direct/${id}/fin`, { method: "POST", keepalive: true }, 20000);

/** Un AVI que le navigateur ne lit pas -> MP4. Le serveur efface les deux fichiers. */
export async function versMp4(fichier) {
  const corps = new FormData();
  corps.append("fichier", fichier, fichier.name);
  return telecharger("/v1/apercu", { method: "POST", body: corps });
}

/** Envoi d'une vidéo ou d'un squelette .npz -> identifiant de l'analyse. Jusqu'à 300 Mo, donc 10 minutes au plus. */
export async function envoyer(fichier, nom, chambre, titre) {
  const corps = new FormData();
  corps.append("fichier", fichier, nom);
  if (chambre) corps.append("chambre", chambre);
  if (titre) corps.append("titre", titre);
  return (await appeler("/v1/analyses", { method: "POST", body: corps }, 600000)).analysis_id;
}
