import serial
import serial.tools.list_ports
import time
import math
import random
from sklearn.ensemble import RandomForestClassifier

# ===========================================================
# 1. MODÈLE MATHÉMATIQUE & IA (HAVERSINE + RANDOM FOREST)
# ===========================================================

def distance_haversine(lat1, lon1, lat2, lon2):
    """
    Calcule la distance en kilomètres entre deux points GPS en utilisant
    la formule de Haversine.
    """
    R = 6371.0 # Rayon moyen de la Terre en kilomètres
    
    # Conversion en radians
    lat1_r, lon1_r, lat2_r, lon2_r = map(math.radians, [lat1, lon1, lat2, lon2])
    
    dlat = lat2_r - lat1_r
    dlon = lon2_r - lon1_r
    
    a = math.sin(dlat / 2)**2 + math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    
    return R * c

print("[IA] Génération et entraînement du Modèle Random Forest pour la Localisation...")
X_train = []
y_train = []

# Génération de 1000 données d'entraînement synthétiques pour le comportement spatial
for _ in range(1000):
    dist = random.uniform(0, 150) # Distance simulée de 0 à 150km
    pin_valide = random.choice([0, 1])
    
    if not pin_valide:
        risque = 2 # Très élevé si le PIN est mauvais
    else:
        if dist <= 3.0: 
            risque = 0 # Léger (Dans le rayon de la maison/travail)
        elif dist <= 15.0: 
            risque = 1 # Doute (Déplacement inhabituel mais possible)
        else: 
            risque = 2 # Très élevé (Trop loin avec PIN pourtant valide -> Vol probable)
            
    X_train.append([dist, pin_valide])
    y_train.append(risque)

# Entraînement du modèle
rf_modele_loc = RandomForestClassifier(n_estimators=100, random_state=42)
rf_modele_loc.fit(X_train, y_train)
print("[IA] Modèle RF Localisation prêt. Seuils: [0: Léger, 1: Doute, 2: Très élevé]")

def evaluer_transaction_localisation(lat, lon, pin_fourni):
    """
    Évalue la transaction via le modèle mathématique et RF
    """
    # Coordonnées BTS de référence (Lubumbashi)
    LAT_MAISON, LON_MAISON = -11.6600, 27.4790
    LAT_TRAVAIL, LON_TRAVAIL = -11.6650, 27.4850
    PIN_ATTENDU = "1208"

    # Calcul distance Minimale via Haversine
    dist_maison = distance_haversine(lat, lon, LAT_MAISON, LON_MAISON)
    dist_travail = distance_haversine(lat, lon, LAT_TRAVAIL, LON_TRAVAIL)
    dist_min = min(dist_maison, dist_travail)

    # Validité PIN
    pin_ok = 1 if pin_fourni == PIN_ATTENDU else 0

    # Prédiction Random Forest
    prediction = rf_modele_loc.predict([[dist_min, pin_ok]])[0]
    seuils = {0: "Léger", 1: "Doute", 2: "Tres eleve"}
    
    decision = seuils[prediction]
    return decision, dist_min

# ===========================================================
# 2. MODULE DE SIMULATION DE TRANSACTION (50 BONS / 50 MAUVAIS)
# ===========================================================

def executer_simulation_100_transactions():
    """
    Exécute une simulation locale de 100 transactions :
    - 50 cas favorables (Bon destinataire, bon PIN '1208')
      -> Parmi eux, Haversine classifie si la position est bonne ou mauvaise.
    - 50 cas défavorables (Mauvais PIN ou coordonnées anormales)
    """
    print("\n" + "=" * 80)
    print(" DÉBUT DE LA SIMULATION : ÉVALUATION DE 100 TRANSACTIONS (50/50)")
    print("=" * 80)
    
    # Coordonnées de référence
    LAT_MAISON, LON_MAISON = -11.6600, 27.4790
    
    stats = {
        "favorables_position_bonne": 0,
        "favorables_position_mauvaise": 0,
        "defavorables": 0,
        "decision_leger": 0,
        "decision_doute": 0,
        "decision_tres_eleve": 0
    }

    # Liste pour stocker le rapport final
    rapport = []

    # 1. Génération des 50 CAS FAVORABLES
    # (Envoi d'argent au numéro 243970000006 avec le PIN correct '1208')
    for i in range(1, 51):
        numero_dest = "243970000006"
        pin = "1208"
        
        # On sépare les 50 cas favorables en :
        # - 25 transactions avec une BONNE position géographique (proche de la maison < 3km)
        # - 25 transactions avec une MAUVAISE position géographique (éloignée > 15km)
        if i <= 25:
            # Très proche de la maison (Lubumbashi)
            lat = LAT_MAISON + random.uniform(-0.01, 0.01)
            lon = LON_MAISON + random.uniform(-0.01, 0.01)
        else:
            # Très loin (ex: Kinshasa ou périphérie éloignée)
            lat = -4.3220 
            lon = 15.3160

        decision, distance = evaluer_transaction_localisation(lat, lon, pin)
        
        # Classification de la position basée sur la distance Haversine
        # Une position est considérée comme "Bonne" si elle est dans la zone de confort (< 3km)
        if distance <= 3.0:
            position_status = "BONNE POSITION"
            stats["favorables_position_bonne"] += 1
        else:
            position_status = "MAUVAISE POSITION"
            stats["favorables_position_mauvaise"] += 1

        # Stats décisions
        if decision == "Léger": stats["decision_leger"] += 1
        elif decision == "Doute": stats["decision_doute"] += 1
        else: stats["decision_tres_eleve"] += 1

        rapport.append({
            "id": i,
            "type": "FAVORABLE",
            "numero": numero_dest,
            "pin": pin,
            "dist": distance,
            "pos_status": position_status,
            "decision": decision
        })

    # 2. Génération des 50 CAS DÉFAVORABLES
    # (Mauvais PIN, ou envoi à un autre numéro, ou coordonnées invalides)
    for i in range(51, 101):
        numero_dest = "243970000006"
        # Mauvais PIN ou mauvaise destination ou coordonnées aléatoires suspectes
        pin = random.choice(["1111", "9999", "1208"])
        
        if pin == "1208":
            # Si le code PIN est bon par hasard, on simule une distance extrême
            lat = -1.2921 # Nairobi
            lon = 36.8219
        else:
            # Mauvais PIN n'importe où
            lat = LAT_MAISON + random.uniform(-0.1, 0.1)
            lon = LON_MAISON + random.uniform(-0.1, 0.1)

        decision, distance = evaluer_transaction_localisation(lat, lon, pin)
        stats["defavorables"] += 1

        # Stats décisions
        if decision == "Léger": stats["decision_leger"] += 1
        elif decision == "Doute": stats["decision_doute"] += 1
        else: stats["decision_tres_eleve"] += 1

        # Pour un cas défavorable, la position n'est pas le seul critère (le PIN est souvent faux)
        position_status = "NON CONFORME"

        rapport.append({
            "id": i,
            "type": "DEFAVORABLE",
            "numero": numero_dest,
            "pin": pin,
            "dist": distance,
            "pos_status": position_status,
            "decision": decision
        })

    # Affichage des résultats individuels (échantillon de logs)
    print("\n--- ÉCHANTILLON DES TRANSACTIONS SIMULÉES ---")
    print(f"{'ID':<4} | {'TYPE':<12} | {'DESTINATAIRE':<13} | {'PIN':<5} | {'DISTANCE':<10} | {'STATUT POS':<18} | {'DÉCISION IA':<12}")
    print("-" * 86)
    
    # Affichage d'un échantillon représentatif de la simulation
    indices_echantillon = list(range(0, 10, 2)) + list(range(25, 35, 2)) + list(range(50, 60, 2))
    for idx in indices_echantillon:
        tx = rapport[idx]
        print(f"{tx['id']:<4} | {tx['type']:<12} | {tx['numero']:<13} | {tx['pin']:<5} | {tx['dist']:>6.2f} km | {tx['pos_status']:<18} | {tx['decision']:<12}")
    
    print("...")
    print("-" * 86)

    # Affichage des statistiques de décision de la simulation
    print("\n--- STATISTIQUES FINALES DE LA SIMULATION ---")
    print(f"Total des cas favorables simulés : 50")
    print(f"  └─ Dont Bonne Position (<3km via Haversine)  : {stats['favorables_position_bonne']}")
    print(f"  └─ Dont Mauvaise Position (>3km via Haversine): {stats['favorables_position_mauvaise']}")
    print(f"Total des cas défavorables simulés             : {stats['defavorables']}")
    print("-" * 50)
    print("DÉCISIONS PRISES PAR LE MODÈLE RANDOM FOREST :")
    print(f"  • Risque Léger      : {stats['decision_leger']} transactions")
    print(f"  • Risque Doute      : {stats['decision_doute']} transactions")
    print(f"  • Risque Très élevé : {stats['decision_tres_eleve']} transactions")
    print("=" * 80 + "\n")


# ===========================================================
# 3. GESTION UART & PASSERELLE SÉRIE
# ===========================================================

def traiter_requete_uart(ligne):
    """ Traite les commandes UART provenant de l'ESP32 """
    if "REQ_SIM_LOC;" in ligne:
        try:
            parts = ligne.split(";")
            numero = parts[1]
            pin = parts[2]
            lat = float(parts[3])
            lon = float(parts[4])
            
            # Appliquer le modèle IA et Mathématique
            decision, distance = evaluer_transaction_localisation(lat, lon, pin)
            
            # Format de réponse
            reponse = f"REP_SIM_LOC;{decision};{distance:.2f}km"
            print(f"[IA Décision] Cible: {numero} | Dist: {distance:.2f}km | PIN: {pin} -> {decision.upper()}")
            return reponse
        except Exception as e:
            print(f"[Erreur Simulation] {e}")
            return "REP_SIM_LOC;Erreur;--km"

    elif "REQ_LOC;" in ligne:
        return "REP_LOC;OK;Validation HLR Reussie"
    
    return None

def est_trame_protocole(ligne):
    return ligne.startswith("REQ_") or ligne.startswith("REP_")

def demarrer_serveur():
    ports = list(serial.tools.list_ports.comports())
    if not ports:
        print("Aucun port série trouvé. Veuillez brancher l'ESP32.")
        return

    # Auto-sélection du premier port pour cet exemple
    port_choisi = ports[0].device
    print(f"[+] Connexion au port {port_choisi} à 115200 bauds...")
    
    try:
        ser = serial.Serial(port_choisi, 115200, timeout=0.1)
        print("[+] PASSERELLE IA SÉCURISÉE ACTIVE ! En attente de trames...")
        
        tampon = ""
        while True:
            donnees_brutes = ser.read(ser.in_waiting or 1)
            if donnees_brutes:
                tampon += donnees_brutes.decode("utf-8", errors="ignore")
                
                while "\n" in tampon:
                    ligne, tampon = tampon.split("\n", 1)
                    ligne = ligne.strip()
                    if not ligne: continue

                    if not est_trame_protocole(ligne):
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
    except Exception as e:
        print(f"[Erreur] {e}")

# ===========================================================
# 4. POINT D'ENTRÉE ET MENU INTERACTIF
# ===========================================================

if __name__ == "__main__":
    print("=" * 60)
    print(" PASSERELLE USSD — MOTEUR IA (Random Forest) & HAVERSINE")
    print("=" * 60)
    
    print("\nChoisissez le mode d'exécution :")
    print("  [1] Lancer le serveur UART Passerelle (Écoute ESP32)")
    print("  [2] Exécuter la simulation de 100 transactions (50 Favorables / 50 Défavorables)")
    
    choix = input("\nEntrez votre choix (1 ou 2) : ").strip()
    
    if choix == "2":
        executer_simulation_100_transactions()
    else:
        demarrer_serveur()
