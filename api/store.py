"""Stockage SQLite de l'API : analyses, événements (alertes), journal des notifications, réglages.

Une connexion par opération : FastAPI appelle ces fonctions depuis plusieurs fils d'exécution.
Le journal `notifications` est ce que le WebSocket diffuse : chaque client lit les lignes qu'il n'a pas encore vues.
"""
import json
import sqlite3
import threading
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
    id TEXT PRIMARY KEY, cree_le REAL, source TEXT, etat TEXT, erreur TEXT, resultat TEXT);
CREATE TABLE IF NOT EXISTS evenements (
    id INTEGER PRIMARY KEY AUTOINCREMENT, analyse_id TEXT, numero INTEGER, statut TEXT, raison TEXT,
    debut_s REAL, fin_s REAL, t_alerte_s REAL, confiance REAL,
    alerte_le REAL, ack_le REAL, ack_par TEXT, escalade_le REAL, verdict_soignant TEXT, commentaire TEXT);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT, evenement_id INTEGER, cree_le REAL);
CREATE TABLE IF NOT EXISTS reglages (cle TEXT PRIMARY KEY, valeur TEXT);
CREATE TABLE IF NOT EXISTS zones (chambre TEXT PRIMARY KEY, valeur TEXT, maj_le REAL);
"""


class Store:
    def __init__(self, chemin):
        self.chemin, self.verrou = str(chemin), threading.Lock()
        with self.cx() as c:
            c.executescript(SCHEMA)
            # base créée avant l'interface : on ajoute les colonnes sans toucher aux lignes existantes
            for table, colonnes in (('analyses', ('chambre TEXT', 'titre TEXT')), ('evenements', ('surface TEXT', 'montre INTEGER'))):
                presentes = {r['name'] for r in c.execute(f'PRAGMA table_info({table})')}
                for col in colonnes:
                    if col.split()[0] not in presentes:
                        c.execute(f'ALTER TABLE {table} ADD COLUMN {col}')

    @contextmanager
    def cx(self):
        with self.verrou:
            c = sqlite3.connect(self.chemin)
            c.row_factory = sqlite3.Row
            try:
                yield c
                c.commit()
            finally:
                c.close()

    # --- analyses ---
    def nouvelle_analyse(self, id_, source, maintenant, chambre=None, titre=None):
        with self.cx() as c:
            c.execute('INSERT INTO analyses (id, cree_le, source, etat, chambre, titre) VALUES (?,?,?,?,?,?)',
                      (id_, maintenant, source, 'en_cours', chambre, titre))

    def terminer(self, id_, resultat, maintenant):
        """Enregistre le résultat ; chaque événement confirmé devient une alerte (horodatée maintenant)."""
        with self.cx() as c:
            c.execute('UPDATE analyses SET etat=?, resultat=? WHERE id=?', ('termine', json.dumps(resultat), id_))
            for e in resultat['evenements']:
                self._ajouter(c, id_, e, maintenant)

    def ajouter_evenement(self, id_, e, maintenant):
        """En direct : l'alerte part tout de suite, sans attendre la fin de la séance."""
        with self.cx() as c:
            self._ajouter(c, id_, e, maintenant)

    def cloturer(self, id_, resultat):
        """Fin d'une séance en direct : ses événements sont déjà enregistrés, il reste à dire de qui le squelette est gardé."""
        with self.cx() as c:
            c.execute('UPDATE analyses SET etat=?, resultat=? WHERE id=?', ('termine', json.dumps(resultat), id_))
            for e in resultat['evenements']:
                c.execute('UPDATE evenements SET montre=? WHERE analyse_id=? AND numero=?', (int(e['montre']), id_, e['numero']))

    @staticmethod
    def _ajouter(c, id_, e, maintenant):
        confirme = e['statut'] == 'confirme'
        cur = c.execute('INSERT INTO evenements (analyse_id, numero, statut, raison, debut_s, fin_s, t_alerte_s,'
                        ' confiance, alerte_le, surface, montre) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                        (id_, e['numero'], e['statut'], e['raison'], e['debut_s'], e['fin_s'], e['t_alerte_s'],
                         e['confiance'], maintenant if confirme else None,
                         json.dumps(e['surface']) if e.get('surface') else None, int(e.get('montre', False))))
        if confirme:
            c.execute('INSERT INTO notifications (type, evenement_id, cree_le) VALUES (?,?,?)', ('alerte', cur.lastrowid, maintenant))

    def interrompre(self):
        """Au démarrage : une analyse restée « en_cours » a été coupée par un arrêt du serveur, elle ne finira jamais."""
        with self.cx() as c:
            for ou, message in (("source='direct'", "séance interrompue par un redémarrage de l'API : ses alertes sont gardées, pas son squelette"),
                                ("source<>'direct'", "analyse interrompue par un redémarrage de l'API : renvoyer le fichier")):
                c.execute(f"UPDATE analyses SET etat='erreur', erreur=? WHERE etat='en_cours' AND {ou}", (message,))

    def echec(self, id_, message):
        with self.cx() as c:
            c.execute('UPDATE analyses SET etat=?, erreur=? WHERE id=?', ('erreur', message, id_))

    def analyse(self, id_):
        with self.cx() as c:
            r = c.execute('SELECT * FROM analyses WHERE id=?', (id_,)).fetchone()
        if r is None:
            return None
        d = dict(r)
        d['resultat'] = json.loads(d['resultat']) if d['resultat'] else None
        return d

    def analyses(self):
        with self.cx() as c:
            return [dict(r) for r in c.execute('SELECT id, cree_le, source, etat, erreur, chambre, titre,'
                                                " json_extract(resultat, '$.resume.verdict') AS verdict FROM analyses"
                                                ' ORDER BY cree_le DESC')]

    # --- événements (avec la chambre et le titre de leur analyse) ---
    EV = 'SELECT e.*, a.chambre, a.titre FROM evenements e LEFT JOIN analyses a ON a.id = e.analyse_id'

    def evenement(self, id_):
        with self.cx() as c:
            r = c.execute(self.EV + ' WHERE e.id=?', (id_,)).fetchone()
        return dict(r) if r else None

    def evenements(self, analyse_id=None, statut=None, verdict=None):
        q, a = self.EV + ' WHERE 1=1', []
        for col, val in (('analyse_id', analyse_id), ('statut', statut), ('verdict_soignant', verdict)):
            if val is not None:
                q += f' AND e.{col}=?'
                a.append(val)
        with self.cx() as c:
            return [dict(r) for r in c.execute(q + ' ORDER BY e.id', a)]

    def accuser(self, id_, par, maintenant):
        """Premier accusé seulement : un second clic ne change ni l'heure ni la personne."""
        with self.cx() as c:
            n = c.execute('UPDATE evenements SET ack_le=?, ack_par=? WHERE id=? AND ack_le IS NULL',
                          (maintenant, par, id_)).rowcount
            if n:
                c.execute('INSERT INTO notifications (type, evenement_id, cree_le) VALUES (?,?,?)', ('accuse', id_, maintenant))
        return bool(n)

    def qualifier(self, id_, verdict, commentaire):
        """Sans commentaire, celui déjà écrit est gardé."""
        with self.cx() as c:
            c.execute('UPDATE evenements SET verdict_soignant=?, commentaire=COALESCE(?, commentaire) WHERE id=?', (verdict, commentaire, id_))

    def escalader(self, delai_s, maintenant):
        """Alertes sans accusé depuis `delai_s` -> escaladées (une seule fois). Renvoie leurs identifiants."""
        with self.cx() as c:
            ids = [r[0] for r in c.execute('SELECT id FROM evenements WHERE alerte_le IS NOT NULL AND ack_le IS NULL'
                                           ' AND escalade_le IS NULL AND ? - alerte_le >= ?', (maintenant, delai_s))]
            for i in ids:
                c.execute('UPDATE evenements SET escalade_le=? WHERE id=?', (maintenant, i))
                c.execute('INSERT INTO notifications (type, evenement_id, cree_le) VALUES (?,?,?)', ('escalade', i, maintenant))
        return ids

    def notifications(self, apres_id):
        with self.cx() as c:
            return [dict(r) for r in c.execute('SELECT * FROM notifications WHERE id>? ORDER BY id', (apres_id,))]

    def derniere_notification(self):
        with self.cx() as c:
            return c.execute('SELECT COALESCE(MAX(id), 0) FROM notifications').fetchone()[0]

    # --- zones d'une chambre (lit, sol...) ---
    def zones(self, chambre):
        with self.cx() as c:
            r = c.execute('SELECT valeur, maj_le FROM zones WHERE chambre=?', (chambre,)).fetchone()
        return dict(json.loads(r['valeur']), maj_le=r['maj_le']) if r else None

    def regler_zones(self, chambre, zones, maintenant):
        with self.cx() as c:
            c.execute('INSERT OR REPLACE INTO zones VALUES (?,?,?)', (chambre, json.dumps(zones), maintenant))

    def decrire(self, analyse_id, surfaces, relations):
        """Zones redessinées sur une analyse : on corrige sa description, jamais ses verdicts ni ses alertes."""
        with self.cx() as c:
            c.execute("UPDATE analyses SET resultat=json_set(resultat, '$.zones', json(?)) WHERE id=?", (json.dumps(surfaces), analyse_id))
            for id_, r in relations.items():
                c.execute('UPDATE evenements SET surface=? WHERE id=?', (json.dumps(r) if r else None, id_))

    # --- réglages ---
    def reglage(self, cle, defaut=None):
        with self.cx() as c:
            r = c.execute('SELECT valeur FROM reglages WHERE cle=?', (cle,)).fetchone()
        return json.loads(r[0]) if r else defaut

    def regler(self, cle, valeur):
        with self.cx() as c:
            c.execute('INSERT OR REPLACE INTO reglages VALUES (?,?)', (cle, json.dumps(valeur)))
