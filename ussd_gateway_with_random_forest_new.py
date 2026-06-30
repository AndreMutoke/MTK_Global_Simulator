"""
============================================================
 PASSERELLE USSD - MOTEUR DE RISQUE IA & SQLITE (OSMO-HLR)
 Fixes v2.1 :
   - Protocole UART unifié : REQ_SOLDE / REQ_TRANS / REQ_LOC / USSD:
   - Ajout du handler REQ_LOC (validation BTS + suivi handover)
   - Correction du bug double-requête dans get_expediteur_par_defaut()
   - Données d'entraînement ML élargies (~60 exemples synthétiques)
   - Anti-brute-force persisté dans la session Python (inchangé)
   - Journalisation complète dans historique_transactions.log
============================================================
"""

import serial
import serial.tools.list_ports
import sys
import time
import sqlite3
import os
import random
from datetime import datetime

# --- MOTEUR DE MACHINE LEARNING ---
try:
    from sklearn.ensemble import RandomForestClassifier
    import numpy as np
    HAS_ML = True
except ImportError:
    HAS_ML = False
    print("[-] Attention: scikit-learn / numpy manquants. Moteur de risque simulé.")
    print("[-] Activation : pip install scikit-learn numpy")

NOM_FICHIER_LOG = "historique_transactions.log"
DB_FILE         = "hlr.db"

# Compteur de tentatives échouées par numéro (Anti-BruteForce, en mémoire)
tentatives_echouees: dict[str, int] = {}

# Liste des Cell-IDs connus (simulés) pour la validation HLR
# Format : cellId (int) -> nom de la zone
CELLID_CONNUS = {
    10243: "Katuba",
    20184: "Kenya Centre",
    30948: "Kamalondo",
    40592: "Kampemba",
    50812: "Ruashi",
    11092: "Gombe",
    22014: "Lingwala",
    33054: "Limete",
    44081: "Ngaliema",
    55073: "Barumbu",
}


# ===========================================================
#  JOURNALISATION
# ===========================================================

def journaliser_activite(message: str) -> None:
    """Écrit l'activité dans le fichier de log (lu par le Dashboard)."""
    horodatage = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(NOM_FICHIER_LOG, "a", encoding="utf-8") as f:
        f.write(f"[{horodatage}] {message}\n")


# ===========================================================
#  MOTEUR DE RISQUE (Random Forest)
# ===========================================================

class MoteurRisque:
    """
    Classifie le risque d'une transaction sur 4 niveaux :
        0 → Léger       1 → Moyen
        2 → Élevé       3 → Très élevé
    Features : [montant_usd, heure_0_23, tentatives_echouees, solde_avant]
    """

    NIVEAUX = {0: "Léger", 1: "Moyen", 2: "Élevé", 3: "Très élevé"}

    def __init__(self):
        self.model = None
        if HAS_ML:
            self.model = RandomForestClassifier(n_estimators=100, random_state=42)
            self._entrainer_modele()

    # ----------------------------------------------------------
    def _generer_donnees_synthetiques(self):
        """
        Génère ~240 exemples synthétiques couvrant l'espace de features.
        Règles métier encodées :
          - Montant > 400 USD ou heure nocturne (0-5h) + montant > 150 → risque élevé
          - Tentatives > 1 → majoration du risque
          - Solde < montant → refusé en aval, mais signal de risque élevé
        """
        random.seed(0)
        X, y = [], []

        def risque_attendu(mont, heure, tent, solde):
            score = 0
            if mont > 400:                           score += 2
            elif mont > 150:                         score += 1
            if heure < 6 or heure > 22:             score += 1
            if tent >= 2:                            score += 2
            elif tent == 1:                          score += 1
            if solde < mont:                         score += 1
            return min(score, 3)

        # Petites transactions diurnes sans erreurs → léger
        for _ in range(60):
            mont  = random.uniform(1, 80)
            heure = random.randint(8, 20)
            tent  = 0
            solde = random.uniform(mont + 5, 500)
            X.append([mont, heure, tent, solde])
            y.append(risque_attendu(mont, heure, tent, solde))

        # Transactions moyennes
        for _ in range(60):
            mont  = random.uniform(50, 200)
            heure = random.randint(0, 23)
            tent  = random.randint(0, 1)
            solde = random.uniform(100, 800)
            X.append([mont, heure, tent, solde])
            y.append(risque_attendu(mont, heure, tent, solde))

        # Grosses transactions
        for _ in range(60):
            mont  = random.uniform(200, 600)
            heure = random.randint(0, 23)
            tent  = random.randint(0, 3)
            solde = random.uniform(0, 1000)
            X.append([mont, heure, tent, solde])
            y.append(risque_attendu(mont, heure, tent, solde))

        # Transactions nocturnes (0h-5h)
        for _ in range(60):
            mont  = random.uniform(50, 500)
            heure = random.randint(0, 5)
            tent  = random.randint(0, 2)
            solde = random.uniform(50, 600)
            X.append([mont, heure, tent, solde])
            y.append(risque_attendu(mont, heure, tent, solde))

        return X, y

    def _entrainer_modele(self):
        X_train, y_train = self._generer_donnees_synthetiques()
        self.model.fit(X_train, y_train)
        print(f"[IA] Modèle Random Forest entraîné sur {len(X_train)} exemples.")

    def evaluer(self, montant: float, heure: int,
                tentatives: int, solde: float) -> str:
        if not HAS_ML or self.model is None:
            return "Inconnu (ML Désactivé)"
        prediction = self.model.predict([[montant, heure, tentatives, solde]])[0]
        return self.NIVEAUX.get(int(prediction), "Moyen")


# Instance globale
moteur_ia = MoteurRisque()


# ===========================================================
#  SÉLECTION DU PORT SÉRIE
# ===========================================================

def selectionner_port() -> str:
    print("Recherche des ports série disponibles...")
    ports = serial.tools.list_ports.comports()
    if not ports:
        print("[-] Aucun port série détecté.")
        sys.exit(1)
    for i, port in enumerate(ports):
        print(f"[{i}] {port.device} - {port.description}")
    while True:
        try:
            idx = int(input("\nSélectionnez le numéro du port de l'ESP32 : "))
            if 0 <= idx < len(ports):
                return ports[idx].device
        except (ValueError, IndexError):
            print("Entrée invalide, réessayez.")


# ===========================================================
#  BASE DE DONNÉES SQLITE
# ===========================================================

def verifier_base_donnees() -> None:
    if not os.path.exists(DB_FILE):
        print(f"[-] ERREUR CRITIQUE : '{DB_FILE}' introuvable.")
        print("[-] Générez les abonnés avec 'generer_abonnes.py' d'abord.")
        sys.exit(1)


def _connexion() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def get_abonne_par_msisdn(msisdn: str) -> dict | None:
    """Récupère les informations complètes d'un abonné via son MSISDN."""
    with _connexion() as conn:
        row = conn.execute(
            """SELECT s.msisdn AS numero_compte, cb.*
               FROM subscriber s
               JOIN comptes_bancaires cb ON s.id = cb.subscriber_id
               WHERE s.msisdn = ?""",
            (msisdn,)
        ).fetchone()
    if row:
        ab = dict(row)
        ab.setdefault("dob", "01011990")
        return ab
    return None


def get_expediteur_par_defaut() -> dict | None:
    """
    Récupère le 1er abonné enregistré pour simuler le téléphone courant.

    FIX : la version originale exécutait la même requête SQL deux fois
    (le `if not row` utilisait le même OFFSET 0). Corrigé : une seule
    requête, clair et sans duplication.
    """
    with _connexion() as conn:
        row = conn.execute(
            """SELECT s.msisdn AS numero_compte, cb.*
               FROM subscriber s
               JOIN comptes_bancaires cb ON s.id = cb.subscriber_id
               WHERE s.msisdn IS NOT NULL
               ORDER BY s.id
               LIMIT 1""",
        ).fetchone()
    if row:
        ab = dict(row)
        ab.setdefault("dob", "01011990")
        return ab
    return None


def update_solde_abonne(msisdn: str, nouveau_solde: float) -> None:
    """Met à jour le solde d'un abonné dans SQLite."""
    with _connexion() as conn:
        conn.execute(
            """UPDATE comptes_bancaires
               SET solde = ?
               WHERE subscriber_id = (SELECT id FROM subscriber WHERE msisdn = ?)""",
            (round(nouveau_solde, 2), msisdn)
        )
        conn.commit()


# ===========================================================
#  TRAITEMENT DES REQUÊTES UART
# ===========================================================

def traiter_req_solde(parts: list[str], expediteur: dict) -> str:
    """Gère REQ_SOLDE;PIN:<pin>"""
    numero_exp      = expediteur["numero_compte"]
    pin_attendu     = expediteur.get("code_pin", "")
    solde           = expediteur.get("solde", 0.0)
    nom_complet     = f"{expediteur.get('nom','').upper()} {expediteur.get('post_nom','').upper()}".strip()

    pin_recu = ""
    for part in parts:
        if part.startswith("PIN:"):
            pin_recu = part.split(":", 1)[1]

    if pin_recu != pin_attendu:
        tentatives_echouees[numero_exp] = tentatives_echouees.get(numero_exp, 0) + 1
        restants = max(0, 3 - tentatives_echouees[numero_exp])
        msg = f"[SÉCURITÉ] PIN incorrect pour {numero_exp}. Essais restants: {restants}"
        print(msg); journaliser_activite(msg)
        return f"REP_SOLDE;ERREUR;Code PIN incorrect.|Essais restants: {restants}"

    tentatives_echouees[numero_exp] = 0
    msg = f"[SOLDE] SUCCES: Consultation par {nom_complet} ({numero_exp})."
    print(msg); journaliser_activite(msg)
    return f"REP_SOLDE;OK;{nom_complet}|Num: {numero_exp}|Solde: {solde:.2f} USD"


def traiter_req_trans(parts: list[str], expediteur: dict) -> str:
    """Gère REQ_TRANS;OPT:…;NUM:…;MONT:…;PIN:…"""
    numero_exp      = expediteur["numero_compte"]
    pin_attendu     = expediteur.get("code_pin", "")
    solde_exp       = expediteur.get("solde", 0.0)
    nom_complet_exp = f"{expediteur.get('nom','').upper()} {expediteur.get('post_nom','').upper()}".strip()
    nom_reel        = expediteur.get("nom", "").upper()
    pnom_reel       = expediteur.get("post_nom", "").upper()

    opt, num_dest, mont, pin_recu = "", "", "0", ""
    for part in parts:
        if part.startswith("OPT:"):   opt      = part.split(":", 1)[1]
        elif part.startswith("NUM:"): num_dest = part.split(":", 1)[1].strip()
        elif part.startswith("MONT:"):mont     = part.split(":", 1)[1]
        elif part.startswith("PIN:"): pin_recu = part.split(":", 1)[1]

    # --- MODE RÉCUPÉRATION KYC ---
    if opt.startswith("RECOVERY_"):
        nom_saisi  = opt.split("_", 1)[1].upper()   # OPT = RECOVERY_<NOM>
        pnom_saisi = mont.upper()                     # MONT = <POSTNOM>
        # pin_recu  = DOB (non vérifié dans cette version)

        msg = f"[KYC] Tentative de récupération pour {numero_exp} (nom={nom_saisi}, pnom={pnom_saisi})"
        print(msg); journaliser_activite(msg)

        if nom_saisi == nom_reel and pnom_saisi == pnom_reel:
            tentatives_echouees[numero_exp] = 0
            succes = f"[KYC] SUCCES: Identité confirmée pour {numero_exp}. Compte débloqué."
            print(succes); journaliser_activite(succes)
            return "REP_TRANS;OK;Identité confirmée.|Votre compte est débloqué.|Veuillez réessayer."
        else:
            echec = f"[KYC] ECHEC: Informations KYC incorrectes pour {numero_exp}."
            print(echec); journaliser_activite(echec)
            return "REP_TRANS;ERREUR;Informations KYC incorrectes.|Le compte reste bloqué."

    # --- VÉRIFICATION PIN ---
    if pin_recu != pin_attendu:
        tentatives_echouees[numero_exp] = tentatives_echouees.get(numero_exp, 0) + 1
        restants = max(0, 3 - tentatives_echouees[numero_exp])
        msg = (f"[SÉCURITÉ] PIN incorrect pour {numero_exp} (transfert). "
               f"Essais restants: {restants}")
        print(msg); journaliser_activite(msg)
        return f"REP_TRANS;ERREUR;Code PIN incorrect.|Essais restants: {restants}"

    tentatives_echouees[numero_exp] = 0

    # --- PARSING DU MONTANT ---
    try:
        montant_float = float(mont.replace("USD", "").replace("FC", "").strip())
    except ValueError:
        return "REP_TRANS;ERREUR;Montant invalide"

    # --- ÉVALUATION DU RISQUE IA ---
    heure_actuelle = datetime.now().hour
    tentatives_actuelles = tentatives_echouees.get(numero_exp, 0)
    niveau_risque = moteur_ia.evaluer(montant_float, heure_actuelle,
                                       tentatives_actuelles, solde_exp)
    msg_ia = (f"[IA] Évaluation risque : montant={montant_float:.2f} USD "
              f"heure={heure_actuelle}h tentatives={tentatives_actuelles} "
              f"solde={solde_exp:.2f} → {niveau_risque}")
    print(msg_ia); journaliser_activite(msg_ia)

    if niveau_risque == "Très élevé":
        fraude = f"[SÉCURITÉ] Alerte Fraude (IA) : Risque Très Élevé pour {numero_exp}. Transaction bloquée."
        print(fraude); journaliser_activite(fraude)
        return "REP_TRANS;ERREUR;Alerte Fraude (IA).|Risque Très Élevé.|Transaction bloquée."

    # --- VÉRIFICATION DU SOLDE ---
    if montant_float <= 0 or solde_exp < montant_float:
        msg = f"[TRANS] ECHEC: Solde insuffisant pour {numero_exp} ({solde_exp:.2f} < {montant_float:.2f})."
        print(msg); journaliser_activite(msg)
        return "REP_TRANS;ERREUR;Solde insuffisant"

    # --- RECHERCHE DU DESTINATAIRE ---
    destinataire = get_abonne_par_msisdn(num_dest)
    if destinataire is None:
        msg = f"[TRANS] ECHEC: Destinataire introuvable ({num_dest})."
        print(msg); journaliser_activite(msg)
        return "REP_TRANS;ERREUR;Destinataire introuvable"

    # --- MISE À JOUR DES SOLDES ---
    solde_dest_ancien   = destinataire.get("solde", 0.0)
    nouveau_solde_exp   = solde_exp - montant_float
    nouveau_solde_dest  = solde_dest_ancien + montant_float

    update_solde_abonne(numero_exp, nouveau_solde_exp)
    update_solde_abonne(num_dest,   nouveau_solde_dest)

    nom_dest = f"{destinataire.get('nom','').upper()} {destinataire.get('post_nom','').upper()}".strip()

    log_msg = (
        f"TRANSACTION VALIDÉE | Risque: {niveau_risque} | "
        f"De: {nom_complet_exp} → Vers: {nom_dest} | "
        f"Montant: {montant_float:.2f} USD | "
        f"Solde exp. après: {nouveau_solde_exp:.2f} USD"
    )
    print(log_msg); journaliser_activite(log_msg)

    return (f"REP_TRANS;OK;"
            f"Transfert effectue!|Risque: {niveau_risque}|"
            f"Vers: {nom_dest}|Montant: {montant_float:.2f} USD")


def traiter_req_loc(parts: list[str]) -> str:
    """
    Gère REQ_LOC;BTS:<cellId1>:<rxLev1>,<cellId2>:<rxLev2>,...
    Valide que les Cell-IDs transmis sont connus du HLR.
    Retourne REP_LOC;OK ou REP_LOC;ERREUR.
    """
    bts_str = ""
    for part in parts:
        if part.startswith("BTS:"):
            bts_str = part.split(":", 1)[1]

    if not bts_str:
        return "REP_LOC;ERREUR;Données BTS manquantes"

    bts_entries = bts_str.split(",")
    cellids_recus = []
    for entry in bts_entries:
        tokens = entry.split(":")
        if len(tokens) >= 1:
            try:
                cellids_recus.append(int(tokens[0]))
            except ValueError:
                pass

    if not cellids_recus:
        return "REP_LOC;ERREUR;Format BTS invalide"

    # Vérification : au moins 1 Cell-ID doit être connu du HLR
    cellids_valides = [cid for cid in cellids_recus if cid in CELLID_CONNUS]
    if not cellids_valides:
        msg = f"[LOC] REJET: Aucun Cell-ID connu parmi {cellids_recus}. Possible BTS pirate."
        print(msg); journaliser_activite(msg)
        return "REP_LOC;ERREUR;Rejet HLR: BTS Invalides/Inconnues"

    zones = [CELLID_CONNUS[cid] for cid in cellids_valides]
    msg = f"[LOC] VALIDATION OK: Cell-IDs={cellids_valides} → Zones={zones}"
    print(msg); journaliser_activite(msg)
    return f"REP_LOC;OK;Validation HLR Reussie|Zones: {','.join(zones)}"


def traiter_requete_uart(ligne: str) -> str:
    """
    Point d'entrée principal du traitement.
    Dispatche selon le préfixe de la trame reçue sur UART.

    Trames supportées :
      REQ_SOLDE;PIN:<pin>
      REQ_TRANS;OPT:<opt>;NUM:<num>;MONT:<mont>;PIN:<pin>
      REQ_LOC;BTS:<btsStr>
      USSD:<code_mmi>      → réponse directe (ping de connexion)
    """
    ligne = ligne.strip()
    if not ligne:
        return ""

    parts = ligne.split(";")
    type_requete = parts[0]

    # --- PING USSD (ouverture de menu, pas besoin d'accès DB) ---
    if type_requete.startswith("USSD:"):
        code = type_requete.split(":", 1)[1] if ":" in type_requete else ""
        msg = f"[USSD] Code MMI reçu: {code}"
        print(msg); journaliser_activite(msg)
        # L'UI gère le menu côté HTML, on confirme juste la réception.
        return "REPONSE;OK;Menu USSD ouvert"

    # --- LOCALISATION / HANDOVER ---
    if type_requete == "REQ_LOC":
        return traiter_req_loc(parts)

    # --- REQUÊTES NÉCESSITANT UN ABONNÉ ---
    expediteur = get_expediteur_par_defaut()
    if not expediteur:
        return "REPONSE;ERREUR;Base de données vide ou inaccessible"

    numero_exp = expediteur.get("numero_compte", "INCONNU")

    # Initialiser le compteur si nécessaire
    if numero_exp not in tentatives_echouees:
        tentatives_echouees[numero_exp] = 0

    # --- VÉRIFICATION VERROUILLAGE ---
    if tentatives_echouees[numero_exp] >= 3:
        msg = f"[SÉCURITÉ] Rejet: Compte {numero_exp} VERROUILLÉ (brute-force détecté)."
        print(msg); journaliser_activite(msg)
        return "REPONSE;ERREUR;COMPTE_BLOQUE"

    # --- DISPATCH ---
    try:
        if type_requete == "REQ_SOLDE":
            return traiter_req_solde(parts, expediteur)
        elif type_requete == "REQ_TRANS":
            return traiter_req_trans(parts, expediteur)
        else:
            msg = f"[-] Trame inconnue reçue: {type_requete}"
            print(msg); journaliser_activite(msg)
            return "REPONSE;ERREUR;Requete inconnue"

    except Exception as e:
        msg = f"[-] Erreur interne : {e}"
        print(msg); journaliser_activite(msg)
        return "REPONSE;ERREUR;Erreur interne serveur"


# ===========================================================
#  BOUCLE PRINCIPALE (écoute UART)
# ===========================================================

def ecouter_esp32(port_com: str, baudrate: int = 115200) -> None:
    print(f"\n[+] Connexion au port {port_com} à {baudrate} bauds...")
    try:
        ser = serial.Serial(port=port_com, baudrate=baudrate, timeout=1)
        ser.flushInput()
        ser.flushOutput()
        print("[+] PASSERELLE IA SÉCURISÉE (SQLITE) ACTIVE ! En attente de trames...\n")
    except serial.SerialException as e:
        print(f"[-] Erreur ouverture port : {e}")
        sys.exit(1)

    tampon = ""   # tampon pour les trames fragmentées

    # Préfixes valides d'une trame protocole ESP32 → Python
    PREFIXES_PROTOCOLE = ("REQ_SOLDE", "REQ_TRANS", "REQ_LOC", "USSD:")

    def est_trame_protocole(ligne: str) -> bool:
        """
        Filtre défensif : retourne True uniquement si la ligne
        est une trame protocole reconnue.

        Cela élimine silencieusement :
          - Les logs ESP-IDF  : "I (93082) MOTOROLA_SIM: ..."
          - Les logs boot ROM : "rst:0x1 (POWERON_RESET)..."
          - Tout autre bruit UART

        Ce filtre est un FILET DE SÉCURITÉ. La vraie solution est
        de configurer CONFIG_ESP_CONSOLE_UART_NUM=1 dans sdkconfig
        pour que les logs ESP_LOG* partent sur UART1 et non UART0.
        """
        return any(ligne.startswith(p) for p in PREFIXES_PROTOCOLE)

    try:
        while True:
            if ser.in_waiting > 0:
                data = ser.read(ser.in_waiting).decode("utf-8", errors="ignore")
                tampon += data

                # Traiter toutes les lignes complètes (terminées par \n)
                while "\n" in tampon:
                    ligne, tampon = tampon.split("\n", 1)
                    ligne = ligne.strip()
                    if not ligne:
                        continue

                    # --- FILTRE : ignorer les logs ESP-IDF et tout bruit UART ---
                    if not est_trame_protocole(ligne):
                        # Afficher en gris pour débogage, sans traiter ni répondre
                        print(f"  [UART bruit ignoré] {ligne[:80]}")
                        continue

                    print(f"\n[ESP32 →] {ligne}")
                    reponse = traiter_requete_uart(ligne)

                    if reponse:
                        print(f"[SERVEUR →] {reponse}")
                        ser.write((reponse + "\n").encode("utf-8"))
                        ser.flush()

            time.sleep(0.01)

    except KeyboardInterrupt:
        print("\n[+] Arrêt demandé par l'utilisateur.")
    finally:
        ser.close()
        print("[+] Port série fermé.")


# ===========================================================
#  POINT D'ENTRÉE
# ===========================================================

if __name__ == "__main__":
    print("=" * 60)
    print(" PASSERELLE USSD — MOTEUR IA (Random Forest) & SQLITE")
    print(" Compatible ESP-IDF / ESP32 — Protocole UART v2.2")
    print("=" * 60)
    verifier_base_donnees()
    port = selectionner_port()
    ecouter_esp32(port)
