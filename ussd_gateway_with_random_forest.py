import time
import random
import re
import numpy as np
try:
    from sklearn.ensemble import RandomForestClassifier
except ImportError:
    print("Erreur: Le module scikit-learn n'est pas installé.")
    print("Veuillez l'installer via: pip install scikit-learn numpy")
    exit(1)

# ===========================================================
#  MOTEUR IA - RANDOM FOREST (SIMULATION 50/50)
# ===========================================================
def generer_donnees_simulation():
    """
    Génère 50 cas favorables (Code 0) et 50 cas défavorables (Code 1).
    Variables observées: [Mont_transac, Locali, IMEI]
    """
    X = []
    y = []
    
    # --- 50 SIMULATIONS : CAS FAVORABLES (Code 0) ---
    # Caractéristiques : Montants normaux, Localisation connue (Zones 1, 2, 3), IMEI de confiance
    imei_confiance = 3589102203  # IMEI habituel
    for _ in range(50):
        mont_transac = round(random.uniform(5.0, 150.0), 2)  # Montant raisonnable
        locali = random.choice([1, 2, 3])                    # Zones de confiance (ID)
        X.append([mont_transac, locali, imei_confiance])
        y.append(0)  # 0 = Correct / Favorable

    # --- 50 SIMULATIONS : CAS DÉFAVORABLES (Code 1) ---
    # Caractéristiques : Montants excessifs, Localisation suspecte, IMEI inconnu/différent
    for _ in range(50):
        mont_transac = round(random.uniform(300.0, 5000.0), 2) # Montant anormal
        locali = random.choice([80, 90, 99])                   # Zones lointaines ou suspectes
        imei_suspect = random.randint(1000000000, 9999999999)  # IMEI inconnu
        X.append([mont_transac, locali, imei_suspect])
        y.append(1)  # 1 = Incorrect / Fraude / Défavorable

    return np.array(X), np.array(y)

print("[IA] Génération des 100 simulations (50 favorables, 50 défavorables)...")
X_train, y_train = generer_donnees_simulation()

# Entraînement du modèle Random Forest
print("[IA] Entraînement du modèle Random Forest en cours...")
modele_rf = RandomForestClassifier(n_estimators=100, random_state=42)
modele_rf.fit(X_train, y_train)
print("[IA] Modèle entraîné avec succès !")

# ===========================================================
#  LOGIQUE DE LA PASSERELLE / TRAITEMENT DES REQUÊTES
# ===========================================================

MOT_DE_PASSE_VALIDE = "1234"

def traiter_requete_uart(ligne):
    """
    Analyse les trames reçues du simulateur ou de l'ESP32.
    Format attendu : REQ_TRANSAC;IMEI:<val>;MONTANT:<val>;LOC:<val>;PWD:<val>
    """
    if ligne.startswith("REQ_TRANSAC;"):
        try:
            # Extraction des données via expressions régulières ou split
            donnees = dict(item.split(":") for item in ligne.split(";")[1:])
            
            imei_str = donnees.get("IMEI", "0")
            montant_str = donnees.get("MONTANT", "0")
            locali_str = donnees.get("LOC", "0")
            pwd = donnees.get("PWD", "")

            # 1. Vérification basique (Mot de passe)
            if pwd != MOT_DE_PASSE_VALIDE:
                return "REP_TRANSAC;1;Erreur: Mot de passe incorrect"

            # 2. Préparation des variables pour l'IA
            imei = float(imei_str)
            mont_transac = float(montant_str)
            locali = float(locali_str)

            # 3. Analyse par le modèle Random Forest
            prediction = modele_rf.predict([[mont_transac, locali, imei]])[0]

            # 4. Décision (0 = Correct, 1 = Incorrect)
            if prediction == 0:
                print(f"[IA RESULTAT] Transaction validée (Code {prediction}).")
                return f"REP_TRANSAC;0;Succes|Tx_Approuvee"
            else:
                print(f"[IA RESULTAT] Alerte Fraude detectee (Code {prediction}).")
                return f"REP_TRANSAC;1;Echec|Anomalie_IA_Detectee"

        except Exception as e:
            return f"REP_TRANSAC;1;Erreur de formatage: {str(e)}"
            
    return None

def est_trame_protocole(ligne):
    return ligne.startswith("REQ_") or ligne.startswith("REP_")

# ===========================================================
#  POINT D'ENTRÉE MOCK (Pour tester sans ESP32)
# ===========================================================
if __name__ == "__main__":
    print("=" * 60)
    print(" PASSERELLE USSD — MOTEUR IA (Random Forest)")
    print(" Tapez une requête manuelle pour tester, ex:")
    print(" REQ_TRANSAC;IMEI:3589102203;MONTANT:50;LOC:2;PWD:1234")
    print(" (Tapez 'quit' pour quitter)")
    print("=" * 60)

    while True:
        try:
            entree = input("\n[ESP32 SIMULÉ →] ")
            if entree.lower() == 'quit':
                break
            
            if not est_trame_protocole(entree):
                print("  [Bruit ignoré, format invalide]")
                continue
                
            reponse = traiter_requete_uart(entree)
            if reponse:
                print(f"[SERVEUR →] {reponse}")
        except KeyboardInterrupt:
            break
            
    print("\n[+] Arrêt de la passerelle.")
